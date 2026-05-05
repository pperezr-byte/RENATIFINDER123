from __future__ import annotations

from data_store import load_library, normalize_entry, save_library, upsert_entry
from google_sheets_store import load_google_sheets_config
from google_sheets_sync import sync_library_to_google_sheets
from playwright_renati import PlaywrightRenatiClient
from renati_discovery import RenatiDiscoveryClient
from renati_watch_store import load_renati_watch_config
from data_store import record_to_entry


def main() -> None:
    library = load_library()
    browser_client = PlaywrightRenatiClient(headed=False)
    discovery_client = RenatiDiscoveryClient()
    refreshed_library = library[:]
    discovered_new = 0
    refreshed = 0
    skipped = 0
    failed = 0

    watch_config = load_renati_watch_config()
    if bool(watch_config.get("enabled")):
        known_targets = {
            str(item.get("handle_url") or item.get("source_url") or "").strip()
            for item in refreshed_library
        }
        discovered_urls: list[str] = []
        collection_urls = list(watch_config.get("collection_urls", []))
        if collection_urls:
            discovered_urls.extend(
                discovery_client.discover_item_urls(
                    collection_urls,
                    max_pages_per_collection=int(watch_config.get("max_pages_per_collection", 2)),
                )
            )
        search_queries = list(watch_config.get("search_queries", []))
        for query in search_queries:
            try:
                discovered_urls.extend(browser_client.search_item_urls(query))
            except Exception:
                failed += 1
        for target in discovered_urls:
            if target in known_targets:
                continue
            try:
                record = browser_client.fetch_record(target)
                entry = record_to_entry(record, source_kind="renati-auto")
                refreshed_library = upsert_entry(refreshed_library, entry)
                known_targets.add(str(entry.get("handle_url") or entry.get("source_url") or "").strip())
                discovered_new += 1
            except Exception:
                failed += 1

    for item in library:
        source_kind = str(item.get("source_kind", ""))
        if not source_kind.startswith("renati"):
            skipped += 1
            continue

        target = str(item.get("handle_url") or item.get("source_url") or "").strip()
        if not target:
            skipped += 1
            continue

        try:
            record = browser_client.fetch_record(target)
            entry = record_to_entry(record, source_kind=source_kind)
            entry["id"] = item["id"]
            entry["status"] = "actualizado"
            refreshed_library = upsert_entry(refreshed_library, entry)
            refreshed += 1
        except Exception as exc:
            failed += 1
            failed_entry = normalize_entry(item)
            failed_entry["status"] = f"error_actualizacion: {exc}"
            refreshed_library = upsert_entry(refreshed_library, failed_entry)

    save_library(refreshed_library)

    config = load_google_sheets_config()
    if bool(config.get("enabled")):
        sync_library_to_google_sheets(refreshed_library, config)

    print(
        f"Actualizacion completada. Nuevos detectados: {discovered_new}. Refrescados: {refreshed}. "
        f"Omitidos: {skipped}. Fallidos: {failed}."
    )


if __name__ == "__main__":
    main()
