from __future__ import annotations

import json
import os
from copy import deepcopy
from pathlib import Path
from typing import Any


def _load_dotenv(path: Path = Path(".env")) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and key not in os.environ:
            os.environ[key] = value


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _merge_env(config: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(config)
    sources = merged.setdefault("sources", {})

    ai = sources.setdefault("ai_search", {})
    if "AI_SEARCH_ENABLED" in os.environ:
        ai["enabled"] = _as_bool(os.environ["AI_SEARCH_ENABLED"])
    if os.environ.get("AI_SEARCH_BASE_URL"):
        ai["base_url"] = os.environ["AI_SEARCH_BASE_URL"]
    if os.environ.get("AI_SEARCH_MODEL"):
        ai["model"] = os.environ["AI_SEARCH_MODEL"]
    if os.environ.get("AI_SEARCH_TIMEOUT_SECONDS"):
        ai["timeout_seconds"] = int(os.environ["AI_SEARCH_TIMEOUT_SECONDS"])

    google = sources.setdefault("google_news", {})
    if "GOOGLE_NEWS_ENABLED" in os.environ:
        google["enabled"] = _as_bool(os.environ["GOOGLE_NEWS_ENABLED"])

    http = merged.setdefault("http", {})
    if os.environ.get("HTTP_USER_AGENT"):
        http["user_agent"] = os.environ["HTTP_USER_AGENT"]
    if os.environ.get("SEC_USER_AGENT"):
        http["sec_user_agent"] = os.environ["SEC_USER_AGENT"]

    return merged


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    _load_dotenv()
    selected = path or os.environ.get("PHARMA_DAILY_CONFIG", "config/settings.json")
    config_path = Path(selected)
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    return _merge_env(raw)


def storage_paths(config: dict[str, Any]) -> dict[str, Path]:
    del config
    return {
        "data": Path(os.environ.get("PHARMA_DAILY_DATA_DIR", "data")),
        "cache": Path(os.environ.get("PHARMA_DAILY_CACHE_DIR", "data/cache")),
        "output": Path(os.environ.get("PHARMA_DAILY_OUTPUT_DIR", "output")),
    }
