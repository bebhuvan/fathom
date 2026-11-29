"""
Hardened, thread-safe local HTTP server (`fathom serve`) serving compiled `site/` pages + `/api/search` & `/api/health`.

Hardened against adversarial audit finding `M4`:
  - Runs schema migrations (`open_db`) ONCE at server startup; per-request handlers open lightweight
    read-only SQLite connections (`PRAGMA query_only=ON; PRAGMA busy_timeout=5000`) with zero DDL lock contention.
  - Shares ONE `NIMRouter` instance across requests so the global `28 RPM` `TokenBucket` rate limit is strictly enforced.
  - Refuses serving `config.root_dir` (`--out-dir .`), disables directory listings (`403`), blocks dotfiles (`/.env`),
    and implements `do_HEAD`.
"""

from __future__ import annotations

import io
import json
import sqlite3
import urllib.parse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fathom.config import FathomConfig
from fathom.db import open_db
from fathom.llm.router import NIMRouter
from fathom.search.engine import search_fathom


def _open_readonly_conn(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only=ON;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


class FathomSiteHandler(SimpleHTTPRequestHandler):
    def __init__(
        self,
        *args,
        config: FathomConfig,
        site_dir: Path,
        shared_router: NIMRouter | None = None,
        **kwargs,
    ) -> None:
        self.fathom_config = config
        self.shared_router = shared_router
        super().__init__(*args, directory=str(site_dir), **kwargs)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def list_directory(self, path: str) -> io.BytesIO | None:
        self.send_error(403, "Directory listing disabled")
        return None

    def _send_json(self, status: int, payload: dict, head_only: bool = False) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not head_only:
            self.wfile.write(raw)

    def _is_dotfile_request(self, raw_path: str) -> bool:
        segments = [seg for seg in urllib.parse.unquote(raw_path).split("/") if seg]
        return any(seg.startswith(".") or seg.endswith(".db") for seg in segments)

    def do_HEAD(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        if self._is_dotfile_request(parsed.path):
            self.send_error(403, "Forbidden")
            return
        if parsed.path == "/api/health":
            self._send_json(200, {"ok": True}, head_only=True)
            return
        super().do_HEAD()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        if self._is_dotfile_request(parsed.path):
            self.send_error(403, "Forbidden")
            return

        if parsed.path == "/api/health":
            try:
                conn = _open_readonly_conn(self.fathom_config.db_path)
                try:
                    items_n = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
                    threads_n = conn.execute("SELECT COUNT(*) FROM threads").fetchone()[0]
                finally:
                    conn.close()
                self._send_json(200, {"ok": True, "items": items_n, "threads": threads_n})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)[:120]})
            return

        if parsed.path == "/api/stream":
            qs = dict(urllib.parse.parse_qsl(parsed.query))
            dom_filter = (qs.get("domain") or qs.get("class") or "").strip().upper()
            reg_filter = (qs.get("region") or "").strip().lower()
            sp = self.fathom_config.site_cache_dir / "stream.json"
            payload = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {"entries": []}
            if isinstance(payload.get("entries"), list):
                entries = payload["entries"]
                if dom_filter:
                    entries = [
                        e for e in entries
                        if e.get("domain_code") == dom_filter or dom_filter in (e.get("secondary_domains") or [])
                    ]
                if reg_filter:
                    entries = [
                        e for e in entries
                        if e.get("region_lens") == reg_filter or (reg_filter == "india" and e.get("india_lens"))
                    ]
                payload["entries"] = entries
                payload["total_entries"] = len(entries)
            self._send_json(200, payload)
            return

        if parsed.path == "/api/network":
            np = self.fathom_config.site_cache_dir / "network.json"
            if not np.exists():
                np = self.fathom_config.site_cache_dir / "connections.json"
            payload = json.loads(np.read_text(encoding="utf-8")) if np.exists() else {"nodes": [], "edges": []}
            self._send_json(200, payload)
            return

        if parsed.path == "/api/search":
            qs = dict(urllib.parse.parse_qsl(parsed.query))
            q = (qs.get("q") or "").strip()[:240]
            tier_raw = (qs.get("tier") or "").strip()
            tier = int(tier_raw) if tier_raw.isdigit() else None
            access = (qs.get("access") or "").strip() or None
            region = (qs.get("region") or "").strip() or None

            try:
                conn = _open_readonly_conn(self.fathom_config.db_path)
                try:
                    result = search_fathom(
                        conn,
                        self.fathom_config,
                        self.shared_router,
                        q,
                        limit=15,
                        tier_filter=tier,
                        access_filter=access,
                        region_filter=region,
                        use_semantic=bool(self.shared_router),
                        use_reranker=bool(self.shared_router),
                    )
                finally:
                    conn.close()
                self._send_json(200, result)
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)[:140]})
            return

        super().do_GET()


def serve_fathom_site(
    config: FathomConfig,
    *,
    site_dir: Path | None = None,
    host: str = "127.0.0.1",
    port: int = 8780,
    enable_live_rerank: bool = False,
) -> None:
    target = (site_dir or (config.root_dir / "site")).resolve()
    if target == config.root_dir.resolve():
        raise ValueError("Refusing to serve workspace root directory over HTTP; pass a dedicated site/ output folder.")

    # Run DB migrations once at startup
    init_conn = open_db(config.db_path)
    init_conn.close()

    shared_router = (
        NIMRouter(config, conn=None)
        if (enable_live_rerank and config.nvidia_api_key)
        else None
    )
    handler_cls = partial(
        FathomSiteHandler,
        config=config,
        site_dir=target,
        shared_router=shared_router,
    )
    with ThreadingHTTPServer((host, port), handler_cls) as httpd:
        print(f"Fathom live at http://{host}:{port} (serving {target})")
        httpd.serve_forever()
