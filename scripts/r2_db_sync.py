#!/usr/bin/env python3
"""Chunked Cloudflare R2 SQLite sync helper for Wrangler.

Wrangler's `r2 object put` enforces a hard 300 MiB single-object upload limit.
This script splits the zstd-compressed SQLite database into <=200 MiB parts,
uploads them under a versioned snapshot prefix, atomically publishes a JSON
manifest with SHA-256 verification, and cleans up superseded snapshot parts.

On restore, it reads the manifest if present (falling back to the legacy
single-object `fathom.db.zst` key on first migration), reassembles the parts,
verifies SHA-256 and byte length, and decompresses into `data/fathom.db`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import secrets
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable

DEFAULT_CHUNK_MIB = 200
DEFAULT_ZSTD_LEVEL = 6
DEFAULT_MANIFEST_KEY = "fathom.db.zst.manifest.json"
DEFAULT_LEGACY_KEY = "fathom.db.zst"
DEFAULT_WRANGLER = "npx wrangler@4.171.0"
SNAPSHOT_PREFIX = "snapshots/"
IO_BUFFER_BYTES = 4 * 1024 * 1024  # 4 MiB streaming buffer

Runner = Callable[[list[str], bool], subprocess.CompletedProcess[str]]


def _default_runner(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=check, text=True)


def _run_with_retry(
    runner: Runner,
    cmd: list[str],
    *,
    check: bool = True,
    retries: int = 3,
    backoff_sec: float = 3.0,
) -> subprocess.CompletedProcess[str]:
    """Retry transient Wrangler R2 network/termination errors with backoff."""
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            proc = runner(cmd, check)
            if proc.returncode == 0 or not check:
                return proc
        except subprocess.CalledProcessError as exc:
            last_exc = exc
            if attempt == retries - 1:
                raise
            wait = backoff_sec * (attempt + 1)
            print(
                f"Transient command error (attempt {attempt + 1}/{retries}); retrying in {wait:.0f}s...",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(wait)
    if last_exc is not None:
        raise last_exc
    return runner(cmd, check)


def _wrangler_cmd(wrangler: str, *args: str) -> list[str]:
    return [*shlex.split(wrangler), *args]


def _default_run_tag() -> str:
    run_id = os.environ.get("GITHUB_RUN_ID")
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "1")
    if run_id:
        return f"gh-{run_id}-{attempt}"
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{ts}-{secrets.token_hex(4)}"


def split_file(src: Path, out_dir: Path, chunk_bytes: int) -> tuple[list[Path], str, int]:
    """Split `src` into sequential chunks <= `chunk_bytes`, returning (paths, sha256, total_size)."""
    if chunk_bytes <= 0:
        raise ValueError("chunk_bytes must be positive")
    hasher = hashlib.sha256()
    parts: list[Path] = []
    total_size = 0
    part_idx = 0

    with src.open("rb") as fin:
        while True:
            part_path = out_dir / f"{src.name}.part.{part_idx:03d}"
            written = 0
            with part_path.open("wb") as fout:
                while written < chunk_bytes:
                    to_read = min(IO_BUFFER_BYTES, chunk_bytes - written)
                    buf = fin.read(to_read)
                    if not buf:
                        break
                    fout.write(buf)
                    hasher.update(buf)
                    written += len(buf)
                    total_size += len(buf)
            if written == 0:
                part_path.unlink(missing_ok=True)
                break
            parts.append(part_path)
            part_idx += 1

    if not parts:
        raise ValueError(f"Source file is empty: {src}")
    return parts, hasher.hexdigest(), total_size


def reassemble_files(part_paths: list[Path], dst: Path) -> tuple[str, int]:
    """Concatenate `part_paths` into `dst`, returning (sha256, total_size)."""
    hasher = hashlib.sha256()
    total_size = 0
    with dst.open("wb") as fout:
        for part in part_paths:
            with part.open("rb") as fin:
                while True:
                    buf = fin.read(IO_BUFFER_BYTES)
                    if not buf:
                        break
                    fout.write(buf)
                    hasher.update(buf)
                    total_size += len(buf)
    return hasher.hexdigest(), total_size


def _try_get_manifest(
    *,
    bucket: str,
    manifest_key: str,
    wrangler: str,
    tmp_dir: Path,
    runner: Runner,
) -> dict | None:
    manifest_path = tmp_dir / "manifest.json"
    proc = runner(
        _wrangler_cmd(
            wrangler,
            "r2",
            "object",
            "get",
            f"{bucket}/{manifest_key}",
            "--file",
            str(manifest_path),
            "--remote",
        ),
        False,
    )
    if proc.returncode != 0 or not manifest_path.exists():
        return None
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def restore_db(
    *,
    bucket: str,
    db_path: Path,
    wrangler: str = DEFAULT_WRANGLER,
    manifest_key: str = DEFAULT_MANIFEST_KEY,
    legacy_key: str = DEFAULT_LEGACY_KEY,
    runner: Runner = _default_runner,
) -> str:
    """Restore `db_path` from R2 (chunked manifest preferred, legacy single object fallback)."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fathom-r2-restore-") as tmp:
        tmp_dir = Path(tmp)
        zst_path = tmp_dir / "fathom.db.zst"
        manifest = _try_get_manifest(
            bucket=bucket,
            manifest_key=manifest_key,
            wrangler=wrangler,
            tmp_dir=tmp_dir,
            runner=runner,
        )

        if manifest is not None:
            parts_keys = manifest.get("parts") or []
            if not isinstance(parts_keys, list) or not parts_keys:
                raise ValueError(f"Invalid R2 manifest {manifest_key}: missing parts")
            part_files: list[Path] = []
            for idx, key in enumerate(parts_keys):
                part_file = tmp_dir / f"part.{idx:03d}"
                _run_with_retry(
                    runner,
                    _wrangler_cmd(
                        wrangler,
                        "r2",
                        "object",
                        "get",
                        f"{bucket}/{key}",
                        "--file",
                        str(part_file),
                        "--remote",
                    ),
                    check=True,
                )
                part_files.append(part_file)

            actual_sha, actual_size = reassemble_files(part_files, zst_path)
            expected_sha = manifest.get("sha256")
            expected_size = manifest.get("size")
            if expected_sha and actual_sha != expected_sha:
                raise RuntimeError(
                    f"SHA-256 mismatch restoring {manifest_key}: "
                    f"expected {expected_sha}, got {actual_sha}"
                )
            if expected_size is not None and actual_size != expected_size:
                raise RuntimeError(
                    f"Size mismatch restoring {manifest_key}: "
                    f"expected {expected_size}, got {actual_size}"
                )
            mode = f"chunked ({len(parts_keys)} parts, {actual_size / (1024 * 1024):.1f} MiB)"
        else:
            print(
                f"Manifest {manifest_key} not found; falling back to legacy {legacy_key}",
                file=sys.stderr,
            )
            _run_with_retry(
                runner,
                _wrangler_cmd(
                    wrangler,
                    "r2",
                    "object",
                    "get",
                    f"{bucket}/{legacy_key}",
                    "--file",
                    str(zst_path),
                    "--remote",
                ),
                check=True,
            )
            mode = f"legacy ({zst_path.stat().st_size / (1024 * 1024):.1f} MiB)"

        runner(["zstd", "-d", "-f", str(zst_path), "-o", str(db_path)], True)
        print(f"Restored {db_path} via {mode}")
        return mode


def persist_db(
    *,
    bucket: str,
    db_path: Path,
    wrangler: str = DEFAULT_WRANGLER,
    manifest_key: str = DEFAULT_MANIFEST_KEY,
    chunk_mib: int = DEFAULT_CHUNK_MIB,
    zstd_level: int = DEFAULT_ZSTD_LEVEL,
    backup_prefix: str | None = None,
    run_tag: str | None = None,
    runner: Runner = _default_runner,
) -> dict:
    """Checkpoint, compress, chunk, upload to R2, publish manifest, and prune prior snapshot."""
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    tag = run_tag or _default_run_tag()
    chunk_bytes = chunk_mib * 1024 * 1024

    runner(["sqlite3", str(db_path), "PRAGMA wal_checkpoint(TRUNCATE);"], True)

    with tempfile.TemporaryDirectory(prefix="fathom-r2-persist-") as tmp:
        tmp_dir = Path(tmp)
        prev_manifest = _try_get_manifest(
            bucket=bucket,
            manifest_key=manifest_key,
            wrangler=wrangler,
            tmp_dir=tmp_dir,
            runner=runner,
        )
        prev_parts: list[str] = (
            list(prev_manifest.get("parts") or []) if isinstance(prev_manifest, dict) else []
        )

        zst_path = tmp_dir / "fathom.db.zst"
        runner(
            ["zstd", "-T0", f"-{zstd_level}", "-f", str(db_path), "-o", str(zst_path)],
            True,
        )

        part_files, sha256, total_size = split_file(zst_path, tmp_dir, chunk_bytes)
        new_parts: list[str] = []
        for idx, part_file in enumerate(part_files):
            key = f"{SNAPSHOT_PREFIX}{tag}/fathom.db.zst.part.{idx:03d}"
            _run_with_retry(
                runner,
                _wrangler_cmd(
                    wrangler,
                    "r2",
                    "object",
                    "put",
                    f"{bucket}/{key}",
                    "--file",
                    str(part_file),
                    "--remote",
                ),
                check=True,
            )
            new_parts.append(key)

        manifest = {
            "version": 1,
            "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "run_tag": tag,
            "sha256": sha256,
            "size": total_size,
            "chunk_mib": chunk_mib,
            "parts": new_parts,
        }
        manifest_file = tmp_dir / "new-manifest.json"
        manifest_file.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        _run_with_retry(
            runner,
            _wrangler_cmd(
                wrangler,
                "r2",
                "object",
                "put",
                f"{bucket}/{manifest_key}",
                "--file",
                str(manifest_file),
                "--remote",
            ),
            check=True,
        )

        if backup_prefix:
            clean_prefix = backup_prefix.strip("/")
            backup_parts: list[str] = []
            for idx, part_file in enumerate(part_files):
                bkey = f"{clean_prefix}/fathom.db.zst.part.{idx:03d}"
                _run_with_retry(
                    runner,
                    _wrangler_cmd(
                        wrangler,
                        "r2",
                        "object",
                        "put",
                        f"{bucket}/{bkey}",
                        "--file",
                        str(part_file),
                        "--remote",
                    ),
                    check=True,
                )
                backup_parts.append(bkey)
            backup_manifest = {**manifest, "parts": backup_parts}
            backup_manifest_file = tmp_dir / "backup-manifest.json"
            backup_manifest_file.write_text(
                json.dumps(backup_manifest, indent=2) + "\n", encoding="utf-8"
            )
            _run_with_retry(
                runner,
                _wrangler_cmd(
                    wrangler,
                    "r2",
                    "object",
                    "put",
                    f"{bucket}/{clean_prefix}/manifest.json",
                    "--file",
                    str(backup_manifest_file),
                    "--remote",
                ),
                check=True,
            )

        # Best-effort cleanup of superseded snapshot parts so R2 storage stays bounded.
        new_set = set(new_parts)
        for old_key in prev_parts:
            if old_key.startswith(SNAPSHOT_PREFIX) and old_key not in new_set:
                runner(
                    _wrangler_cmd(
                        wrangler,
                        "r2",
                        "object",
                        "delete",
                        f"{bucket}/{old_key}",
                        "--remote",
                    ),
                    False,
                )

        print(
            f"Persisted {db_path} ({total_size / (1024 * 1024):.1f} MiB compressed) "
            f"in {len(new_parts)} part(s) under {SNAPSHOT_PREFIX}{tag}/"
        )
        return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chunked R2 SQLite sync helper")
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--bucket", required=True, help="Cloudflare R2 bucket name")
    common.add_argument("--db", default="data/fathom.db", help="Path to SQLite DB")
    common.add_argument("--wrangler", default=DEFAULT_WRANGLER, help="Wrangler CLI command")
    common.add_argument("--manifest-key", default=DEFAULT_MANIFEST_KEY, help="R2 manifest key")

    p_restore = sub.add_parser("restore", parents=[common])
    p_restore.add_argument("--legacy-key", default=DEFAULT_LEGACY_KEY)

    p_persist = sub.add_parser("persist", parents=[common])
    p_persist.add_argument("--chunk-mib", type=int, default=DEFAULT_CHUNK_MIB)
    p_persist.add_argument("--zstd-level", type=int, default=DEFAULT_ZSTD_LEVEL)
    p_persist.add_argument("--backup-prefix", default=None)
    p_persist.add_argument("--run-tag", default=None)

    args = parser.parse_args(argv)
    if args.command == "restore":
        restore_db(
            bucket=args.bucket,
            db_path=Path(args.db),
            wrangler=args.wrangler,
            manifest_key=args.manifest_key,
            legacy_key=args.legacy_key,
        )
    elif args.command == "persist":
        persist_db(
            bucket=args.bucket,
            db_path=Path(args.db),
            wrangler=args.wrangler,
            manifest_key=args.manifest_key,
            chunk_mib=args.chunk_mib,
            zstd_level=args.zstd_level,
            backup_prefix=args.backup_prefix,
            run_tag=args.run_tag,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
