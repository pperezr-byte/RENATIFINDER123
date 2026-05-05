from __future__ import annotations

import json
from pathlib import Path


CONFIG_FILE = Path("google_sheets_config.json")


DEFAULT_CONFIG = {
    "enabled": False,
    "spreadsheet_id": "",
    "worksheet_name": "RENATI",
    "credentials_path": "service_account.json",
}


def load_google_sheets_config() -> dict[str, object]:
    if not CONFIG_FILE.exists():
        return dict(DEFAULT_CONFIG)
    raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    return normalize_google_sheets_config(raw)


def save_google_sheets_config(config: dict[str, object]) -> None:
    CONFIG_FILE.write_text(
        json.dumps(normalize_google_sheets_config(config), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def normalize_google_sheets_config(config: dict[str, object]) -> dict[str, object]:
    normalized = dict(DEFAULT_CONFIG)
    normalized.update(config or {})
    normalized["enabled"] = bool(normalized.get("enabled", False))
    normalized["spreadsheet_id"] = str(normalized.get("spreadsheet_id", "")).strip()
    normalized["worksheet_name"] = str(normalized.get("worksheet_name", "RENATI")).strip() or "RENATI"
    normalized["credentials_path"] = str(normalized.get("credentials_path", "service_account.json")).strip() or "service_account.json"
    return normalized
