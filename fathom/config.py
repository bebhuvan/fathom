"""Centralized configuration, environment loading, and validated runtime defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SMALLWEB_BLOGS = Path("/home/bebhuvan/Documents/Bhuvan/A main projects/smallweb/data/blogs.json")
DEFAULT_SMALLWEB_DB = Path("/home/bebhuvan/Documents/Bhuvan/A main projects/smallweb/data/smallweb.db")
DEFAULT_PROXY_URL = "https://smallweb-rss.pages.dev/api/fetch-rss"


def load_dotenv(dotenv_path: Path | None = None, override: bool = False) -> dict[str, str]:
    path = dotenv_path or (ROOT_DIR / ".env")
    loaded: dict[str, str] = {}
    if not path.exists():
        return loaded
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        loaded[key] = val
        if override or key not in os.environ:
            os.environ[key] = val
    return loaded


def _parse_int(val: str | None, default: int, min_val: int = 0) -> int:
    try:
        parsed = int((val or "").strip())
        return parsed if parsed >= min_val else default
    except ValueError:
        return default


def _parse_float(val: str | None, default: float, min_val: float = 0.0) -> float:
    try:
        parsed = float((val or "").strip())
        return parsed if parsed >= min_val else default
    except ValueError:
        return default


def normalize_proxy_endpoint(raw_url: str | None, fallback: str = DEFAULT_PROXY_URL) -> str:
    """
    Normalize Cloudflare RSS proxy URL so we never double-append `/fetch-rss`.
    Supports:
      - `https://smallweb-rss.pages.dev/api/fetch-rss` -> kept as-is
      - `https://my-worker.workers.dev` -> appends `/fetch-rss`
    """
    candidate = (raw_url or "").strip() or fallback
    parts = urlsplit(candidate)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return fallback
    clean = candidate.rstrip("/")
    if clean.endswith("/fetch-rss"):
        return clean
    return f"{clean}/fetch-rss"


@dataclass(frozen=True)
class FathomConfig:
    root_dir: Path = ROOT_DIR
    db_path: Path = ROOT_DIR / "data" / "fathom.db"
    sources_registry_path: Path = ROOT_DIR / "data" / "sources.json"
    pdf_cache_dir: Path = ROOT_DIR / "data" / "pdfs"
    site_cache_dir: Path = ROOT_DIR / "data" / "site_cache"
    smallweb_blogs_path: Path = DEFAULT_SMALLWEB_BLOGS
    smallweb_db_path: Path = DEFAULT_SMALLWEB_DB

    # Credentials
    nvidia_api_key: str = ""
    gemini_api_key: str = ""
    openalex_api_key: str = ""

    # Proxy & Feed Fetching (modeled on smallweb/scripts/lib/fetch-config.js)
    substack_proxy_url: str = DEFAULT_PROXY_URL
    feed_concurrency: int = 8
    substack_batch_size: int = 3
    substack_batch_delay_sec: float = 5.0
    feed_timeout_sec: int = 25
    max_items_per_feed: int = 15
    max_future_days: int = 2
    stream_window_hours: int = 72
    soundings_max_age_days: int = 14

    # PDF & OCR Waterfall Limits
    pdf_download_timeout_sec: int = 25
    pdf_max_bytes: int = 25_000_000
    max_ocr_pages_per_pdf: int = 6
    max_vlm_table_pages_per_pdf: int = 2

    # NVIDIA NIM Rate Limiting (40 RPM hosted limit -> safe 28 RPM default)
    nim_rpm_ceiling: float = 28.0
    nim_max_retries: int = 3
    warnings: list[str] = field(default_factory=list)

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None, load_env_file: bool = True) -> "FathomConfig":
        if load_env_file and env is None:
            load_dotenv()
        src = env if env is not None else dict(os.environ)
        warnings: list[str] = []

        raw_proxy = src.get("SUBSTACK_PROXY_URL") or src.get("PROXY_URL") or ""
        proxy_url = normalize_proxy_endpoint(raw_proxy, DEFAULT_PROXY_URL)
        if not raw_proxy.strip():
            warnings.append(f"SUBSTACK_PROXY_URL empty; defaulting to verified smallweb proxy ({DEFAULT_PROXY_URL})")

        nvidia_key = src.get("NVIDIA_API_KEY", "").strip()
        gemini_key = src.get("GEMINI_API_KEY", "").strip()
        openalex_key = src.get("OPENALEX_API_KEY", "").strip()
        if not nvidia_key:
            warnings.append("NVIDIA_API_KEY is unset; live NIM calls will be unavailable")

        db_override = src.get("FATHOM_DB_PATH", "").strip()
        db_path = Path(db_override) if db_override else (ROOT_DIR / "data" / "fathom.db")

        return cls(
            root_dir=ROOT_DIR,
            db_path=db_path,
            sources_registry_path=ROOT_DIR / "data" / "sources.json",
            pdf_cache_dir=ROOT_DIR / "data" / "pdfs",
            site_cache_dir=ROOT_DIR / "data" / "site_cache",
            nvidia_api_key=nvidia_key,
            gemini_api_key=gemini_key,
            openalex_api_key=openalex_key,
            substack_proxy_url=proxy_url,
            feed_concurrency=_parse_int(src.get("FEED_CONCURRENCY"), 8, min_val=1),
            substack_batch_size=_parse_int(src.get("SUBSTACK_BATCH_SIZE"), 3, min_val=1),
            substack_batch_delay_sec=_parse_float(src.get("SUBSTACK_BATCH_DELAY_SEC"), 5.0, min_val=0.0),
            feed_timeout_sec=_parse_int(src.get("FEED_TIMEOUT_SEC"), 25, min_val=5),
            max_items_per_feed=_parse_int(src.get("MAX_ITEMS_PER_FEED"), 15, min_val=1),
            max_future_days=_parse_int(src.get("MAX_FUTURE_DAYS"), 2, min_val=0),
            stream_window_hours=_parse_int(src.get("STREAM_WINDOW_HOURS"), 72, min_val=12),
            soundings_max_age_days=_parse_int(src.get("SOUNDINGS_MAX_AGE_DAYS"), 14, min_val=1),
            nim_rpm_ceiling=_parse_float(src.get("NIM_RPM_CEILING"), 28.0, min_val=1.0),
            nim_max_retries=_parse_int(src.get("NIM_MAX_RETRIES"), 3, min_val=0),
            warnings=warnings,
        )
