from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from renati_client import RenatiRecord


SESSION_FILE = Path("renati_storage_state.json")
BRIDGE_FILE = Path("playwright_bridge.py")


class PlaywrightRenatiClient:
    def __init__(self, headed: bool = True, timeout_ms: int = 90000) -> None:
        self.headed = headed
        self.timeout_ms = timeout_ms

    def bootstrap_session(self, source_url: str) -> str:
        payload = self._run_bridge("bootstrap", source_url)
        session_path = str(payload.get("session_file", SESSION_FILE))
        return session_path

    def fetch_record(self, handle_or_url: str) -> RenatiRecord:
        payload = self._run_bridge("fetch", handle_or_url)
        record = payload["record"]
        return RenatiRecord(
            source_url=record["source_url"],
            title=record["title"],
            authors=record.get("authors", []),
            advisors=record.get("advisors", []),
            keywords=record.get("keywords", []),
            institution=record.get("institution"),
            publication_year=record.get("publication_year"),
            publication_date=record.get("publication_date"),
            handle_url=record.get("handle_url"),
            abstract=record.get("abstract"),
            abstract_en=record.get("abstract_en"),
            ordered_metadata=record.get("ordered_metadata", {}),
            raw_metadata=record.get("raw_metadata", {}),
        )

    def search_item_urls(self, query: str, max_pages: int = 1) -> list[str]:
        payload = self._run_bridge("search", query, extra_args=["--max-pages", str(max_pages)])
        return [str(url).strip() for url in payload.get("item_urls", []) if str(url).strip()]

    def has_session(self) -> bool:
        return SESSION_FILE.exists()

    def clear_session(self) -> None:
        if SESSION_FILE.exists():
            SESSION_FILE.unlink()

    def _run_bridge(self, command: str, target: str, extra_args: list[str] | None = None) -> dict[str, object]:
        if not BRIDGE_FILE.exists():
            raise RuntimeError("No existe el archivo puente de Playwright.")

        command_args = [
            sys.executable,
            str(BRIDGE_FILE),
            command,
            target,
            "--timeout-ms",
            str(self.timeout_ms),
            "--headed",
            "1" if self.headed else "0",
        ]
        if extra_args:
            command_args.extend(extra_args)

        completed = subprocess.run(
            command_args,
            capture_output=True,
            text=True,
            check=False,
        )

        if completed.returncode != 0:
            stderr = completed.stderr.strip() or completed.stdout.strip()
            raise RuntimeError(
                "Fallo la ejecucion de Playwright en el proceso externo.\n"
                f"Detalle: {stderr}"
            )

        try:
            return json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                "El proceso de Playwright no devolvio una respuesta JSON valida.\n"
                f"Salida: {completed.stdout}"
            ) from exc
