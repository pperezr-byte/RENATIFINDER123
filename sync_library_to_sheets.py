from __future__ import annotations

from data_store import load_library
from google_sheets_store import load_google_sheets_config
from google_sheets_sync import sync_library_to_google_sheets


def main() -> None:
    library = load_library()
    config = load_google_sheets_config()
    result = sync_library_to_google_sheets(library, config)
    print(
        f"Sincronizacion completada: {result['rows_written']} filas en "
        f"{result['worksheet_name']}."
    )


if __name__ == "__main__":
    main()
