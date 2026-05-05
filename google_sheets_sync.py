from __future__ import annotations

from pathlib import Path

from analytics import (
    build_citation_summary,
    build_geography_summary,
    build_publication_year_summary,
)
from data_store import build_table_rows


SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


class GoogleSheetsSyncError(RuntimeError):
    pass


def sync_library_to_google_sheets(
    items: list[dict[str, object]],
    config: dict[str, object],
) -> dict[str, object]:
    validate_google_sheets_config(config)
    rows = build_table_rows(items)
    headers = list(rows[0].keys()) if rows else default_headers()
    values = [headers] + [[row.get(header, "") for header in headers] for row in rows]

    service = build_sheets_service(str(config["credentials_path"]))
    spreadsheet_id = str(config["spreadsheet_id"])
    worksheet_name = str(config["worksheet_name"])

    ensure_worksheet_exists(service, spreadsheet_id, worksheet_name)

    service.spreadsheets().values().clear(
        spreadsheetId=spreadsheet_id,
        range=worksheet_name,
    ).execute()

    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=f"{worksheet_name}!A1",
        valueInputOption="RAW",
        body={"values": values},
    ).execute()

    sync_summary_sheet(
        service,
        spreadsheet_id,
        "Resumen Geografia",
        build_geography_summary(items),
        ["Pais de publicacion", "ISO3", "Cantidad de trabajos"],
    )
    sync_summary_sheet(
        service,
        spreadsheet_id,
        "Resumen Anios",
        build_publication_year_summary(items),
        ["Anio de publicacion", "Cantidad de trabajos"],
    )
    sync_summary_sheet(
        service,
        spreadsheet_id,
        "Resumen Citacion",
        build_citation_summary(items),
        ["Quintil de citado", "Cantidad de trabajos"],
    )

    return {
        "rows_written": len(rows),
        "worksheet_name": worksheet_name,
        "spreadsheet_id": spreadsheet_id,
    }


def validate_google_sheets_config(config: dict[str, object]) -> None:
    spreadsheet_id = str(config.get("spreadsheet_id", "")).strip()
    worksheet_name = str(config.get("worksheet_name", "")).strip()
    credentials_path = str(config.get("credentials_path", "")).strip()

    if not spreadsheet_id:
        raise GoogleSheetsSyncError("Falta el spreadsheet_id de Google Sheets.")
    if not worksheet_name:
        raise GoogleSheetsSyncError("Falta el nombre de la hoja o pestaÃ±a de Google Sheets.")
    if not credentials_path:
        raise GoogleSheetsSyncError("Falta la ruta del archivo JSON de la cuenta de servicio.")
    if not Path(credentials_path).exists():
        raise GoogleSheetsSyncError(
            f"No encuentro el archivo de credenciales: {credentials_path}"
        )


def build_sheets_service(credentials_path: str):
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise GoogleSheetsSyncError(
            "Faltan dependencias de Google Sheets. Ejecuta `pip install -r requirements.txt`."
        ) from exc

    credentials = service_account.Credentials.from_service_account_file(
        credentials_path,
        scopes=SCOPES,
    )
    return build("sheets", "v4", credentials=credentials)


def ensure_worksheet_exists(service, spreadsheet_id: str, worksheet_name: str) -> None:
    spreadsheet = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    existing_titles = {
        sheet["properties"]["title"]
        for sheet in spreadsheet.get("sheets", [])
    }
    if worksheet_name in existing_titles:
        return

    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={
            "requests": [
                {
                    "addSheet": {
                        "properties": {
                            "title": worksheet_name,
                        }
                    }
                }
            ]
        },
    ).execute()


def default_headers() -> list[str]:
    return list(build_table_rows([])[0].keys()) if build_table_rows([]) else [
        "Grado",
        "Universidad/Facultad",
        "Disciplina",
        "Nivel",
        "Jurado",
        "Universidad",
        "Autor(DNI)",
        "Tipo de trabajo",
        "Titulo del trabajo",
        "Topico o tema",
        "Fuente",
        "Permisos",
        "Pais de publicacion",
        "Lenguaje",
        "Handle",
        "Formato",
        "Abstract",
        "Fecha de publicacion",
        "Fecha disponible",
        "Autores RENATI",
        "Asesor/Tutor",
        "ID",
        "Titulo",
        "Autores",
        "Asesores",
        "Fecha",
        "Keywords",
        "Resumen ES",
        "Abstract EN",
        "APA",
        "Vancouver",
        "BibTeX",
        "Institucion",
        "URL",
        "Estado",
        "Origen",
    ]

def sync_summary_sheet(
    service,
    spreadsheet_id: str,
    worksheet_name: str,
    rows: list[dict[str, object]],
    headers: list[str],
) -> None:
    ensure_worksheet_exists(service, spreadsheet_id, worksheet_name)
    values = [headers] + [[row.get(header, "") for header in headers] for row in rows]
    service.spreadsheets().values().clear(
        spreadsheetId=spreadsheet_id,
        range=worksheet_name,
    ).execute()
    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=f"{worksheet_name}!A1",
        valueInputOption="RAW",
        body={"values": values},
    ).execute()
