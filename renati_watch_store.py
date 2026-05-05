from __future__ import annotations

import json
from pathlib import Path


CONFIG_FILE = Path("renati_watch_config.json")

DEFAULT_CONFIG = {
    "enabled": False,
    "collection_urls": [],
    "search_queries": [],
    "max_pages_per_collection": 2,
}


def load_renati_watch_config() -> dict[str, object]:
    if not CONFIG_FILE.exists():
        return dict(DEFAULT_CONFIG)
    raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    return normalize_renati_watch_config(raw)


def save_renati_watch_config(config: dict[str, object]) -> None:
    CONFIG_FILE.write_text(
        json.dumps(normalize_renati_watch_config(config), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def normalize_renati_watch_config(config: dict[str, object]) -> dict[str, object]:
    normalized = dict(DEFAULT_CONFIG)
    normalized.update(config or {})
    collection_urls = normalized.get("collection_urls", [])
    if isinstance(collection_urls, str):
        collection_urls = [line.strip() for line in collection_urls.splitlines() if line.strip()]
    normalized["collection_urls"] = [str(url).strip() for url in collection_urls if str(url).strip()]
    search_queries = normalized.get("search_queries", [])
    if isinstance(search_queries, str):
        search_queries = [line.strip() for line in search_queries.splitlines() if line.strip()]
    normalized["search_queries"] = [str(query).strip() for query in search_queries if str(query).strip()]
    normalized["enabled"] = bool(normalized.get("enabled", False))
    try:
        normalized["max_pages_per_collection"] = max(1, int(normalized.get("max_pages_per_collection", 2)))
    except (TypeError, ValueError):
        normalized["max_pages_per_collection"] = 2
    return normalized
