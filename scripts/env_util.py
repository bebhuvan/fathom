"""Minimal zero-dependency .env loader for Fathom scripts."""

from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_ENV_PATH = ROOT_DIR / ".env"


def load_dotenv(env_path: Path = DEFAULT_ENV_PATH) -> dict[str, str]:
    """Load KEY=VALUE pairs from .env into os.environ (without overriding existing env)."""
    loaded: dict[str, str] = {}
    if not env_path.exists():
        return loaded

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ and value:
            os.environ[key] = value
        if value:
            loaded[key] = value
    return loaded


def require_nvidia_key(env_path: Path = DEFAULT_ENV_PATH) -> str:
    """Return NVIDIA_API_KEY or raise a clear actionable SystemExit."""
    load_dotenv(env_path)
    key = os.environ.get("NVIDIA_API_KEY", "").strip()
    if not key:
        raise SystemExit(
            f"Missing NVIDIA_API_KEY.\n"
            f"Paste your `nvapi-...` key after `NVIDIA_API_KEY=` in:\n"
            f"  {env_path}\n"
            f"Get a free key at: https://build.nvidia.com/"
        )
    return key


def require_gemini_key(env_path: Path = DEFAULT_ENV_PATH) -> str:
    """Return GEMINI_API_KEY or raise a clear actionable SystemExit."""
    load_dotenv(env_path)
    key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    if not key:
        raise SystemExit(
            f"Missing GEMINI_API_KEY.\n"
            f"Paste your Google AI Studio key after `GEMINI_API_KEY=` in:\n"
            f"  {env_path}\n"
            f"Get a free key at: https://aistudio.google.com/apikey"
        )
    return key
