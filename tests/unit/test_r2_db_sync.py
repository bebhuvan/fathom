from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "r2_db_sync.py"
_SPEC = importlib.util.spec_from_file_location("r2_db_sync", _SCRIPT_PATH)
assert _SPEC and _SPEC.loader
r2_db_sync = importlib.util.module_from_spec(_SPEC)
sys.modules["r2_db_sync"] = r2_db_sync
_SPEC.loader.exec_module(r2_db_sync)


class FakeR2Runner:
    """In-memory fake for wrangler r2 object get/put/delete + sqlite3 + zstd."""

    def __init__(self, initial_objects: dict[str, bytes] | None = None) -> None:
        self.objects: dict[str, bytes] = dict(initial_objects or {})
        self.calls: list[list[str]] = []

    def __call__(self, cmd: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
        self.calls.append(cmd)
        if cmd[0] == "sqlite3":
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if cmd[0] == "zstd":
            if "-d" in cmd:
                src = Path(cmd[cmd.index("-f") + 1])
                dst = Path(cmd[cmd.index("-o") + 1])
                raw = src.read_bytes()
                assert raw.startswith(b"ZSTD:")
                dst.write_bytes(raw[5:])
            else:
                src = Path(cmd[cmd.index("-f") + 1])
                dst = Path(cmd[cmd.index("-o") + 1])
                dst.write_bytes(b"ZSTD:" + src.read_bytes())
            return subprocess.CompletedProcess(cmd, 0, "", "")

        # Wrangler command: [..., "r2", "object", op, "<bucket>/<key>", ...]
        op_idx = cmd.index("object") + 1
        op = cmd[op_idx]
        target = cmd[op_idx + 1]
        _, key = target.split("/", 1)

        if op == "put":
            file_path = Path(cmd[cmd.index("--file") + 1])
            self.objects[key] = file_path.read_bytes()
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if op == "get":
            file_path = Path(cmd[cmd.index("--file") + 1])
            if key not in self.objects:
                if check:
                    raise subprocess.CalledProcessError(1, cmd)
                return subprocess.CompletedProcess(cmd, 1, "", "NoSuchKey")
            file_path.write_bytes(self.objects[key])
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if op == "delete":
            self.objects.pop(key, None)
            return subprocess.CompletedProcess(cmd, 0, "", "")

        raise AssertionError(f"Unexpected command: {cmd}")


@pytest.mark.unit
def test_split_and_reassemble_round_trip(tmp_path: Path) -> None:
    payload = b"0123456789abcdef" * 100 + b"tail"
    src = tmp_path / "sample.zst"
    src.write_bytes(payload)

    parts, sha, size = r2_db_sync.split_file(src, tmp_path, chunk_bytes=500)
    assert len(parts) == 4
    assert size == len(payload)
    assert all(p.stat().st_size <= 500 for p in parts)

    out = tmp_path / "reassembled.zst"
    r_sha, r_size = r2_db_sync.reassemble_files(parts, out)
    assert r_sha == sha
    assert r_size == size
    assert out.read_bytes() == payload


@pytest.mark.unit
def test_persist_and_restore_chunked_with_cleanup_and_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = FakeR2Runner()
    db_path = tmp_path / "fathom.db"
    payload_v1 = b"A" * 2500
    db_path.write_bytes(payload_v1)

    # Use tiny chunk size by patching split_file's chunk_bytes via chunk_mib=1?
    # Better: use payload > 2 MiB with chunk_mib=1 so we exercise real multi-part chunking.
    payload_v1 = (b"alpha-beta-gamma" * 100_000)  # ~1.6 MB -> 2 parts at 1 MiB
    db_path.write_bytes(payload_v1)

    m1 = r2_db_sync.persist_db(
        bucket="fathom-pipeline",
        db_path=db_path,
        chunk_mib=1,
        run_tag="run-1",
        runner=runner,
    )
    assert len(m1["parts"]) == 2
    assert "fathom.db.zst.manifest.json" in runner.objects
    for key in m1["parts"]:
        assert key in runner.objects

    # Second persist with backup prefix should delete run-1 snapshot parts and create backup parts
    payload_v2 = b"delta-epsilon!!" * 110_000
    db_path.write_bytes(payload_v2)
    m2 = r2_db_sync.persist_db(
        bucket="fathom-pipeline",
        db_path=db_path,
        chunk_mib=1,
        run_tag="run-2",
        backup_prefix="backups/fathom-2026-12-14",
        runner=runner,
    )
    assert len(m2["parts"]) == 2
    # Old run-1 parts were cleaned up
    for old_key in m1["parts"]:
        assert old_key not in runner.objects
    # New run-2 parts and daily backup exist
    for new_key in m2["parts"]:
        assert new_key in runner.objects
    assert "backups/fathom-2026-12-14/manifest.json" in runner.objects
    backup_manifest = json.loads(runner.objects["backups/fathom-2026-12-14/manifest.json"])
    assert len(backup_manifest["parts"]) == 2
    for bkey in backup_manifest["parts"]:
        assert bkey in runner.objects

    # Restore into a fresh path and verify exact bytes
    restored = tmp_path / "restored.db"
    mode = r2_db_sync.restore_db(bucket="fathom-pipeline", db_path=restored, runner=runner)
    assert mode.startswith("chunked (2 parts")
    assert restored.read_bytes() == payload_v2


@pytest.mark.unit
def test_restore_falls_back_to_legacy_single_object(tmp_path: Path) -> None:
    legacy_payload = b"legacy-sqlite-bytes"
    runner = FakeR2Runner(initial_objects={"fathom.db.zst": b"ZSTD:" + legacy_payload})
    db_path = tmp_path / "fathom.db"

    mode = r2_db_sync.restore_db(bucket="fathom-pipeline", db_path=db_path, runner=runner)
    assert mode.startswith("legacy")
    assert db_path.read_bytes() == legacy_payload


@pytest.mark.unit
def test_restore_rejects_corrupted_chunk(tmp_path: Path) -> None:
    runner = FakeR2Runner()
    db_path = tmp_path / "fathom.db"
    db_path.write_bytes(b"hello-world" * 1000)

    m = r2_db_sync.persist_db(
        bucket="fathom-pipeline",
        db_path=db_path,
        chunk_mib=1,
        run_tag="run-corrupt",
        runner=runner,
    )
    # Corrupt the stored part
    part_key = m["parts"][0]
    runner.objects[part_key] = b"CORRUPTED"

    with pytest.raises(RuntimeError, match="SHA-256 mismatch"):
        r2_db_sync.restore_db(bucket="fathom-pipeline", db_path=tmp_path / "out.db", runner=runner)
