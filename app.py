from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import requests
import streamlit as st
import streamlit.components.v1 as components

from analytics import (
    build_citation_summary,
    build_geography_summary,
    build_publication_year_summary,
)
from citation_formatter import build_citations
from data_store import (
    ORDERED_METADATA_FIELDS,
    build_csv_content,
    build_record_from_entry,
    build_table_rows,
    delete_entry,
    export_csv,
    load_library,
    record_to_entry,
    save_library,
    upsert_entry,
)
from google_sheets_store import load_google_sheets_config, save_google_sheets_config
from google_sheets_sync import GoogleSheetsSyncError, sync_library_to_google_sheets
from playwright_renati import PlaywrightRenatiClient
from renati_client import RenatiClient, RenatiRecord
from renati_watch_store import load_renati_watch_config, save_renati_watch_config
from tabular_import import parse_uploaded_table


EXPORT_FILE = Path("library_export.csv")
ORDERED_METADATA_LABELS = {
    "grado": "Grado",
    "universidad/facultad": "Universidad/facultad",
    "disciplina": "Disciplina",
    "nivel": "Nivel",
    "jurado": "Jurado",
    "universidad": "Universidad",
    "autor(dni)": "Autor(DNI)",
    "tipo de trabajo": "Tipo de trabajo",
    "titulo del trabajo": "Titulo del trabajo",
    "topico o tema": "Topico o tema",
    "fuente": "Fuente",
    "permisos": "Permisos",
    "pais de publicacion": "Pais de publicacion",
    "lenguaje": "Lenguaje",
    "handle": "Handle",
    "formato": "Formato",
    "abstract": "Abstract",
    "fecha de publicacion": "Fecha de publicacion",
    "fecha disponible": "Fecha disponible",
    "autores": "Autores",
    "asesor/tutor": "Asesor/tutor",
}
PRIMARY_DETAIL_FIELDS = list(ORDERED_METADATA_FIELDS)
TABLE_TO_METADATA_FIELD = {
    "Grado": "grado",
    "Universidad/Facultad": "universidad/facultad",
    "Disciplina": "disciplina",
    "Nivel": "nivel",
    "Jurado": "jurado",
    "Universidad": "universidad",
    "Autor(DNI)": "autor(dni)",
    "Tipo de trabajo": "tipo de trabajo",
    "Titulo del trabajo": "titulo del trabajo",
    "Topico o tema": "topico o tema",
    "Fuente": "fuente",
    "Permisos": "permisos",
    "Pais de publicacion": "pais de publicacion",
    "Lenguaje": "lenguaje",
    "Handle": "handle",
    "Formato": "formato",
    "Abstract": "abstract",
    "Fecha de publicacion": "fecha de publicacion",
    "Fecha disponible": "fecha disponible",
    "Autores RENATI": "autores",
    "Asesor/Tutor": "asesor/tutor",
}
INLINE_REPLACE_ALL_LABEL = "Todas las columnas editables"
INLINE_READONLY_COLUMNS = ["ID", "APA", "Vancouver", "BibTeX"]

st.set_page_config(page_title="Biblioteca RENATI", page_icon="📚", layout="wide")


def inject_styles() -> None:
    st.markdown(
        """
        <style>
            :root {
                --bg: #f6f1e8;
                --card: #fffaf2;
                --ink: #1f2937;
                --muted: #6b7280;
                --border: #d6c7ac;
            }
            .stApp {
                background:
                    radial-gradient(circle at top left, rgba(15,118,110,0.18), transparent 30%),
                    radial-gradient(circle at top right, rgba(180,83,9,0.14), transparent 26%),
                    linear-gradient(180deg, #fcfaf6 0%, var(--bg) 100%);
                color: var(--ink);
            }
            .hero {
                background: linear-gradient(135deg, rgba(15,118,110,0.96), rgba(17,94,89,0.9));
                color: white;
                padding: 1.4rem 1.6rem;
                border-radius: 22px;
                box-shadow: 0 22px 55px rgba(15,118,110,0.18);
                margin-bottom: 1rem;
            }
            .metric-card {
                background: rgba(255,250,242,0.9);
                border: 1px solid var(--border);
                border-radius: 18px;
                padding: 1rem 1.1rem;
                min-height: 108px;
            }
            .mini-label {
                color: var(--muted);
                text-transform: uppercase;
                font-size: 0.72rem;
                letter-spacing: 0.08em;
                margin-bottom: 0.3rem;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def ensure_state() -> None:
    defaults = {
        "record": None,
        "citations": {},
        "last_error": "",
        "refresh_count": 0,
        "last_source": "https://renati.sunedu.gob.pe/item/019ce079-e1e4-7061-9f00-9e057654ab55",
        "source_input": "https://renati.sunedu.gob.pe/item/019ce079-e1e4-7061-9f00-9e057654ab55",
        "search_input": "",
        "library": load_library(),
        "selected_entry_id": "",
        "last_sync_message": "",
        "search_result_urls": [],
        "last_batch_ids": [],
        "manual_batch_urls": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value
    if not st.session_state.selected_entry_id and st.session_state.library:
        st.session_state.selected_entry_id = st.session_state.library[0]["id"]
    if "client" not in st.session_state:
        st.session_state.client = RenatiClient()
    if "browser_client" not in st.session_state:
        st.session_state.browser_client = PlaywrightRenatiClient(headed=True)
    if "google_sheets_config" not in st.session_state:
        st.session_state.google_sheets_config = load_google_sheets_config()
    if "renati_watch_config" not in st.session_state:
        st.session_state.renati_watch_config = load_renati_watch_config()


def persist_library() -> None:
    save_library(st.session_state.library)
    auto_sync_google_sheets()


def auto_sync_google_sheets() -> None:
    if bool(st.session_state.google_sheets_config.get("enabled")):
        sync_google_sheets_now(silent=True)


def sync_google_sheets_now(silent: bool = False) -> bool:
    try:
        result = sync_library_to_google_sheets(st.session_state.library, st.session_state.google_sheets_config)
        st.session_state.last_sync_message = f"Google Sheets actualizado: {result['rows_written']} filas en {result['worksheet_name']}."
        return True
    except GoogleSheetsSyncError as exc:
        st.session_state.last_error = str(exc)
        if not silent:
            st.error(str(exc))
        return False
    except Exception as exc:
        st.session_state.last_error = f"Error sincronizando con Google Sheets: {exc}"
        if not silent:
            st.error(st.session_state.last_error)
        return False


def set_active_record(record: RenatiRecord) -> None:
    st.session_state.record = record
    st.session_state.citations = build_citations(record)
    st.session_state.refresh_count += 1


def add_record_to_library(record: RenatiRecord, source_kind: str) -> None:
    entry = record_to_entry(record, source_kind=source_kind)
    st.session_state.library = upsert_entry(st.session_state.library, entry)
    st.session_state.selected_entry_id = str(entry["id"])
    persist_library()
    set_active_record(record)


def add_records_to_library(records: list[RenatiRecord], source_kind: str) -> None:
    batch_ids = []
    for record in records:
        entry = record_to_entry(record, source_kind=source_kind)
        st.session_state.library = upsert_entry(st.session_state.library, entry)
        batch_ids.append(str(entry["id"]))
        st.session_state.selected_entry_id = str(entry["id"])
    st.session_state.last_batch_ids = batch_ids
    persist_library()
    if records:
        set_active_record(records[0])


def split_semicolon_list(value: str) -> list[str]:
    return [part.strip() for part in value.split(";") if part.strip()]


def build_record_from_form_data(
    title: str,
    authors: str,
    advisors: str,
    institution: str,
    publication_year: str,
    publication_date: str,
    keywords: str,
    handle_url: str,
    abstract_es: str,
    abstract_en: str,
    ordered_metadata_updates: dict[str, str] | None = None,
) -> RenatiRecord:
    author_list = split_semicolon_list(authors)
    advisor_list = split_semicolon_list(advisors)
    keyword_list = split_semicolon_list(keywords)
    cleaned_handle = handle_url.strip() or "manual"
    cleaned_title = title.strip() or "Sin titulo"
    cleaned_institution = institution.strip()
    cleaned_publication_date = publication_date.strip() or publication_year.strip()
    ordered_metadata = {
        "grado": "",
        "universidad/facultad": "",
        "disciplina": "",
        "nivel": "",
        "jurado": "",
        "universidad": cleaned_institution,
        "autor(dni)": "",
        "tipo de trabajo": "",
        "titulo del trabajo": cleaned_title,
        "topico o tema": " | ".join(keyword_list),
        "fuente": "",
        "permisos": "",
        "pais de publicacion": "",
        "lenguaje": "",
        "handle": cleaned_handle,
        "formato": "",
        "abstract": abstract_es.strip(),
        "fecha de publicacion": cleaned_publication_date,
        "fecha disponible": "",
        "autores": " | ".join(author_list),
        "asesor/tutor": " | ".join(advisor_list),
    }
    if ordered_metadata_updates:
        for key, value in ordered_metadata_updates.items():
            if key in ordered_metadata:
                ordered_metadata[key] = (value or "").strip()
    return RenatiRecord(
        source_url=cleaned_handle,
        title=cleaned_title,
        authors=author_list,
        advisors=advisor_list,
        keywords=keyword_list,
        institution=cleaned_institution or None,
        publication_year=publication_year.strip() or None,
        publication_date=cleaned_publication_date or None,
        handle_url=handle_url.strip() or None,
        abstract=abstract_es.strip() or None,
        abstract_en=abstract_en.strip() or None,
        ordered_metadata=ordered_metadata,
    )

def import_uploaded_table(uploaded_file) -> None:
    if uploaded_file is None:
        st.session_state.last_error = "Selecciona un archivo CSV o XLSX para importarlo."
        return
    entries = parse_uploaded_table(uploaded_file.name, uploaded_file.getvalue())
    if not entries:
        st.warning("El archivo no produjo registros importables.")
        return
    batch_ids = []
    for entry in entries:
        st.session_state.library = upsert_entry(st.session_state.library, entry)
        batch_ids.append(str(entry["id"]))
    st.session_state.last_batch_ids = batch_ids
    persist_library()
    st.success(f"Se importaron {len(entries)} registros desde el archivo.")


def load_record(source_value: str) -> None:
    try:
        record = st.session_state.client.fetch_record(source_value)
        st.session_state.last_error = ""
        add_record_to_library(record, source_kind="renati")
    except Exception as exc:
        st.session_state.last_error = str(exc)


def load_record_with_browser(source_value: str) -> None:
    try:
        record = st.session_state.browser_client.fetch_record(source_value)
        st.session_state.last_error = ""
        add_record_to_library(record, source_kind="renati-browser")
    except Exception as exc:
        st.session_state.last_error = str(exc)


def bootstrap_browser_session(source_value: str) -> None:
    try:
        st.session_state.browser_client.bootstrap_session(source_value.strip() or st.session_state.last_source)
        st.session_state.last_error = ""
        st.success("Sesion del navegador guardada.")
    except Exception as exc:
        st.session_state.last_error = str(exc)


def search_bulk_urls(query: str, max_pages: int) -> None:
    try:
        st.session_state.search_result_urls = st.session_state.browser_client.search_item_urls(query, max_pages=max_pages)
        st.session_state.last_error = ""
    except Exception as exc:
        st.session_state.last_error = str(exc)


def import_search_results(source_kind: str = "renati-search") -> None:
    urls = list(st.session_state.search_result_urls)
    if not urls:
        st.session_state.last_error = "Primero ejecuta la busqueda para obtener resultados."
        return
    imported_records = []
    failed = 0
    for url in urls:
        try:
            imported_records.append(st.session_state.browser_client.fetch_record(url))
        except Exception:
            failed += 1
    if imported_records:
        add_records_to_library(imported_records, source_kind=source_kind)
        st.success(f"Se importaron {len(imported_records)} trabajos desde la busqueda.")
    if failed:
        st.warning(f"No pude importar {failed} resultados del lote actual.")


def import_direct_item_urls(urls_text: str, source_kind: str = "renati-direct-batch") -> None:
    urls = [line.strip() for line in urls_text.splitlines() if line.strip()]
    if not urls:
        st.session_state.last_error = "Pega al menos una URL directa de RENATI."
        return
    imported_records = []
    failed = 0
    for url in urls:
        try:
            imported_records.append(st.session_state.browser_client.fetch_record(url))
        except Exception:
            failed += 1
    if imported_records:
        add_records_to_library(imported_records, source_kind=source_kind)
        st.success(f"Se importaron {len(imported_records)} trabajos desde URLs directas.")
    if failed:
        st.warning(f"No pude importar {failed} URLs del lote pegado.")


def get_selected_entry() -> dict[str, object] | None:
    selected_id = st.session_state.selected_entry_id
    for entry in st.session_state.library:
        if entry["id"] == selected_id:
            return entry
    return None


def select_entry(entry_id: str) -> None:
    st.session_state.selected_entry_id = entry_id
    entry = get_selected_entry()
    if entry:
        set_active_record(build_record_from_entry(entry))


def render_sidebar() -> tuple[bool, int]:
    with st.sidebar:
        st.header("Control")
        auto_refresh = st.toggle("Autoactualizar", value=False)
        refresh_seconds = st.slider("Delay de refresco (segundos)", min_value=5, max_value=60, value=10, step=5)
        st.divider()
        st.subheader("Google Sheets")
        with st.form("google_sheets_config_form"):
            sheets_enabled = st.toggle("Sincronizacion automatica", value=bool(st.session_state.google_sheets_config.get("enabled", False)))
            spreadsheet_id = st.text_input("Spreadsheet ID", value=str(st.session_state.google_sheets_config.get("spreadsheet_id", "")))
            worksheet_name = st.text_input("Nombre de la hoja", value=str(st.session_state.google_sheets_config.get("worksheet_name", "RENATI")))
            credentials_path = st.text_input("Ruta del JSON de servicio", value=str(st.session_state.google_sheets_config.get("credentials_path", "service_account.json")))
            save_settings = st.form_submit_button("Guardar configuracion", width="stretch")
        if save_settings:
            save_google_sheets_settings(sheets_enabled, spreadsheet_id, worksheet_name, credentials_path)
            st.success("Configuracion de Google Sheets guardada.")
        if st.button("Sincronizar ahora con Google Sheets", width="stretch") and sync_google_sheets_now():
            st.success(st.session_state.last_sync_message)
        if st.session_state.last_sync_message:
            st.caption(st.session_state.last_sync_message)
        st.divider()
        st.subheader("Vigilancia RENATI")
        with st.form("renati_watch_config_form"):
            watch_enabled = st.toggle("Descubrir trabajos nuevos", value=bool(st.session_state.renati_watch_config.get("enabled", False)))
            collection_urls_text = st.text_area("Colecciones RENATI a vigilar", value="\n".join(st.session_state.renati_watch_config.get("collection_urls", [])))
            search_queries_text = st.text_area("Busquedas RENATI a vigilar", value="\n".join(st.session_state.renati_watch_config.get("search_queries", [])))
            max_pages = st.number_input("Paginas por coleccion", min_value=1, max_value=20, value=int(st.session_state.renati_watch_config.get("max_pages_per_collection", 2)), step=1)
            save_watch_settings = st.form_submit_button("Guardar vigilancia", width="stretch")
        if save_watch_settings:
            save_renati_watch_settings(watch_enabled, collection_urls_text, search_queries_text, int(max_pages))
            st.success("Configuracion de vigilancia RENATI guardada.")
    return auto_refresh, refresh_seconds


def render_header() -> None:
    st.markdown(
        """
        <div class="hero">
            <h1>Biblioteca de citaciones basada en RENATI</h1>
            <p>Organiza trabajos, metadatos y citas en una sola interfaz, con edicion completa, importacion por archivo, analitica y sincronizacion a Google Sheets.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_metrics() -> None:
    total_items = len(st.session_state.library)
    total_manual = sum(1 for item in st.session_state.library if item["source_kind"] == "manual")
    total_renati = sum(1 for item in st.session_state.library if str(item["source_kind"]).startswith("renati"))
    browser_session = "lista" if st.session_state.browser_client.has_session() else "pendiente"
    cols = st.columns(4)
    labels = ["Trabajos guardados", "Cargas manuales", "Importados de RENATI", "Sesion navegador"]
    values = [str(total_items), str(total_manual), str(total_renati), browser_session]
    for col, label, value in zip(cols, labels, values):
        with col:
            st.markdown(f'<div class="metric-card"><div class="mini-label">{label}</div><strong>{value}</strong></div>', unsafe_allow_html=True)


def render_capture_panel() -> None:
    st.subheader("Captura")
    tabs = st.tabs(["Desde RENATI", "Con navegador", "Busqueda masiva", "URLs directas", "Carga manual", "Importar CSV/XLSX"])

    with tabs[0]:
        source_value = st.text_input("Pega una URL o handle de RENATI", key="source_input")
        c1, c2 = st.columns([0.65, 0.35])
        with c1:
            if st.button("Importar desde RENATI", type="primary", width="stretch"):
                st.session_state.last_source = source_value
                load_record(source_value)
        with c2:
            if st.button("Reintentar captura", width="stretch"):
                st.session_state.last_source = source_value
                load_record(source_value)

    with tabs[1]:
        source_value = st.text_input("URL o handle para preparar la sesion/importar", key="browser_source_input", value=st.session_state.last_source)
        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("1. Preparar sesion", width="stretch"):
                bootstrap_browser_session(source_value)
        with c2:
            if st.button("2. Importar con navegador", type="primary", width="stretch"):
                load_record_with_browser(source_value)
        with c3:
            if st.button("Borrar sesion guardada", width="stretch"):
                st.session_state.browser_client.clear_session()
                st.success("Sesion eliminada.")
                st.rerun()

    with tabs[2]:
        bulk_query = st.text_input("Busqueda masiva en RENATI", key="bulk_search_query", value="mercados virtuales")
        bulk_pages = st.number_input("Paginas de resultados a revisar", min_value=1, max_value=20, value=3, step=1)
        c1, c2 = st.columns(2)
        with c1:
            if st.button("1. Buscar resultados RENATI", type="primary", width="stretch"):
                search_bulk_urls(bulk_query, int(bulk_pages))
        with c2:
            if st.button("2. Importar metadata del lote", width="stretch"):
                import_search_results()
        if st.session_state.search_result_urls:
            st.dataframe([{"URL detectada": url} for url in st.session_state.search_result_urls], width="stretch", hide_index=True)

    with tabs[3]:
        direct_urls_text = st.text_area("URLs directas de RENATI", key="manual_batch_urls", height=180)
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Importar lote desde URLs directas", type="primary", width="stretch"):
                import_direct_item_urls(direct_urls_text)
        with c2:
            if st.button("Limpiar lote pegado", width="stretch"):
                st.session_state.manual_batch_urls = ""
                st.rerun()

    with tabs[4]:
        with st.form("manual_library_form"):
            title = st.text_input("Titulo")
            authors = st.text_input("Autores")
            advisors = st.text_input("Asesores")
            institution = st.text_input("Institucion")
            publication_year = st.text_input("Ano")
            publication_date = st.text_input("Fecha completa")
            keywords = st.text_input("Keywords")
            handle_url = st.text_input("URL o handle")
            abstract_es = st.text_area("Resumen en espanol")
            abstract_en = st.text_area("Abstract en ingles")
            submitted = st.form_submit_button("Guardar trabajo", width="stretch")
        if submitted:
            add_record_to_library(build_record_from_form_data(title, authors, advisors, institution, publication_year, publication_date, keywords, handle_url, abstract_es, abstract_en), source_kind="manual")
            st.success("Trabajo guardado en la biblioteca.")

    with tabs[5]:
        uploaded_file = st.file_uploader("Subir archivo tabular", type=["csv", "xlsx", "xls"])
        if st.button("Importar archivo a la biblioteca", type="primary", width="stretch"):
            import_uploaded_table(uploaded_file)


def build_editable_rows(items: list[dict[str, object]]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for row in build_table_rows(items):
        next_row = dict(row)
        next_row["Eliminar"] = False
        rows.append(next_row)
    return rows


def split_table_list(value: object) -> list[str]:
    text = str(value or "").replace("|", ";")
    return [part.strip() for part in text.replace(",", ";").split(";") if part.strip()]


def infer_publication_year(value: object, fallback: object = "") -> str:
    text = str(value or fallback or "").strip()
    digits = "".join(char for char in text if char.isdigit())
    return digits[:4] if len(digits) >= 4 else str(fallback or "").strip()


def update_entry_from_table_row(entry: dict[str, object], row: dict[str, object]) -> dict[str, object]:
    ordered_metadata_updates = {
        field: str(row.get(label, "")).strip()
        for label, field in TABLE_TO_METADATA_FIELD.items()
    }
    publication_date = str(row.get("Fecha", "")).strip()
    updated_record = build_record_from_form_data(
        str(row.get("Titulo", "")).strip(),
        "; ".join(split_table_list(row.get("Autores", ""))),
        "; ".join(split_table_list(row.get("Asesores", ""))),
        str(row.get("Institucion", "")).strip(),
        infer_publication_year(publication_date, entry.get("publication_year", "")),
        publication_date,
        "; ".join(split_table_list(row.get("Keywords", ""))),
        str(row.get("URL", "")).strip() or str(entry.get("handle_url") or entry.get("source_url") or ""),
        str(row.get("Resumen ES", "")).strip(),
        str(row.get("Abstract EN", "")).strip(),
        ordered_metadata_updates,
    )
    updated_entry = record_to_entry(updated_record, source_kind=str(row.get("Origen", "")).strip() or str(entry.get("source_kind", "manual")))
    updated_entry["id"] = str(entry.get("id", ""))
    updated_entry["status"] = str(row.get("Estado", "")).strip() or str(entry.get("status", "editado"))
    updated_entry["fetched_at"] = str(entry.get("fetched_at", ""))
    return updated_entry


def save_table_edits(edited_rows: list[dict[str, object]], scope_label: str) -> None:
    rows_by_id = {}
    deleted_ids: set[str] = set()
    for row in edited_rows:
        entry_id = str(row.get("ID", "")).strip()
        if not entry_id:
            continue
        rows_by_id[entry_id] = row
        if bool(row.get("Eliminar", False)):
            deleted_ids.add(entry_id)

    updated_library: list[dict[str, object]] = []
    updated_count = 0
    deleted_count = 0
    for entry in st.session_state.library:
        entry_id = str(entry.get("id", ""))
        if entry_id in deleted_ids:
            deleted_count += 1
            continue
        if entry_id in rows_by_id:
            updated_library.append(update_entry_from_table_row(entry, rows_by_id[entry_id]))
            updated_count += 1
        else:
            updated_library.append(entry)

    st.session_state.library = updated_library
    if st.session_state.selected_entry_id in deleted_ids:
        st.session_state.selected_entry_id = st.session_state.library[0]["id"] if st.session_state.library else ""
    current_entry = get_selected_entry()
    if current_entry:
        set_active_record(build_record_from_entry(current_entry))
    else:
        st.session_state.record = None
        st.session_state.citations = {}
    persist_library()
    st.success(f"{scope_label}: {updated_count} filas guardadas y {deleted_count} eliminadas.")


def apply_quick_replace(edited_rows: list[dict[str, object]], target_column: str, find_text: str, replace_text: str, scope_label: str) -> None:
    if not find_text:
        st.warning("Escribe el texto que quieres reemplazar.")
        return
    edited_rows = [dict(row) for row in edited_rows]
    editable_columns = [column for column in edited_rows[0].keys() if column not in INLINE_READONLY_COLUMNS + ["Eliminar"]] if edited_rows else []
    target_columns = editable_columns if target_column == INLINE_REPLACE_ALL_LABEL else [target_column]
    replacements = 0
    for row in edited_rows:
        for column in target_columns:
            original = str(row.get(column, ""))
            updated = original.replace(find_text, replace_text)
            if updated != original:
                row[column] = updated
                replacements += 1
    if replacements == 0:
        st.info("No se encontraron coincidencias para reemplazar en el conjunto visible.")
        return
    save_table_edits(edited_rows, scope_label)
    st.success(f"{scope_label}: se aplicaron {replacements} reemplazos.")


def render_editable_grid(items: list[dict[str, object]], *, editor_key: str, scope_label: str) -> None:
    rows = build_editable_rows(items)
    if not rows:
        st.info("No hay filas para mostrar en esta vista.")
        return
    editable_df = pd.DataFrame(rows)
    disabled_columns = [column for column in editable_df.columns if column in INLINE_READONLY_COLUMNS]
    column_config = {
        "Eliminar": st.column_config.CheckboxColumn(
            "Eliminar",
            help="Marca la fila si quieres borrarla al guardar.",
            default=False,
        ),
        "ID": st.column_config.TextColumn("ID"),
        "APA": st.column_config.TextColumn("APA", width="large"),
        "Vancouver": st.column_config.TextColumn("Vancouver", width="large"),
        "BibTeX": st.column_config.TextColumn("BibTeX", width="large"),
    }
    edited_df = st.data_editor(
        editable_df,
        key=editor_key,
        hide_index=True,
        width="stretch",
        num_rows="fixed",
        disabled=disabled_columns,
        column_config=column_config,
    )
    action_col, replace_col, download_col = st.columns([0.26, 0.44, 0.30])
    with action_col:
        if st.button(f"Guardar cambios de {scope_label.lower()}", key=f"save_{editor_key}", width="stretch"):
            save_table_edits(edited_df.to_dict("records"), scope_label)
            st.rerun()
    with replace_col:
        replace_options = [INLINE_REPLACE_ALL_LABEL] + [column for column in editable_df.columns if column not in INLINE_READONLY_COLUMNS + ["Eliminar"]]
        target_column = st.selectbox("Reemplazar en", options=replace_options, key=f"replace_col_{editor_key}")
        find_text = st.text_input("Buscar", key=f"find_{editor_key}")
        replace_text = st.text_input("Reemplazar por", key=f"replace_{editor_key}")
        if st.button(f"Aplicar reemplazo en {scope_label.lower()}", key=f"replace_btn_{editor_key}", width="stretch"):
            apply_quick_replace(edited_df.to_dict("records"), target_column, find_text, replace_text, scope_label)
            st.rerun()
    with download_col:
        st.caption("Las citas quedan visibles pero se regeneran automaticamente al guardar cualquier cambio de fila.")
def render_batch_preview() -> None:
    if not st.session_state.last_batch_ids:
        return
    batch_ids = set(st.session_state.last_batch_ids)
    batch_items = [item for item in st.session_state.library if str(item.get("id")) in batch_ids]
    if batch_items:
        st.subheader("Vista previa del ultimo lote importado")
        st.caption("Puedes editar, eliminar o reemplazar valores directamente desde esta vista antes de seguir trabajando.")
        render_editable_grid(batch_items, editor_key="batch_preview_editor", scope_label="Vista previa")


def render_analytics_dashboard() -> None:
    st.subheader("Analitica")
    if not st.session_state.library:
        st.info("Todavia no hay datos suficientes para construir graficos.")
        return
    geography_rows = build_geography_summary(st.session_state.library)
    publication_year_rows = build_publication_year_summary(st.session_state.library)
    citation_rows = build_citation_summary(st.session_state.library)

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Geografia de publicaciones**")
        geography_df = pd.DataFrame(geography_rows)
        st.dataframe(geography_df, width="stretch", hide_index=True)
        map_df = geography_df[geography_df["ISO3"] != ""].copy() if not geography_df.empty else pd.DataFrame()
        if not map_df.empty:
            fig = px.choropleth(map_df, locations="ISO3", color="Cantidad de trabajos", hover_name="Pais de publicacion", color_continuous_scale="Tealgrn", projection="natural earth", title="Mapa mundial de publicaciones")
            fig.update_layout(margin={"l": 0, "r": 0, "t": 50, "b": 0})
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("Aun no hay suficientes codigos de pais para mostrar el mapa.")
    with col2:
        st.markdown("**Publicaciones por anio**")
        years_df = pd.DataFrame(publication_year_rows)
        st.dataframe(years_df, width="stretch", hide_index=True)
        if not years_df.empty:
            fig = px.bar(years_df, x="Anio de publicacion", y="Cantidad de trabajos", title="Cantidad de publicaciones por anio", color_discrete_sequence=["#0f766e"])
            fig.update_layout(margin={"l": 0, "r": 0, "t": 50, "b": 0})
            st.plotly_chart(fig, width="stretch")

    st.markdown("**Citado y quintiles**")
    if citation_rows:
        citation_df = pd.DataFrame(citation_rows)
        st.dataframe(citation_df, width="stretch", hide_index=True)
        fig = px.bar(citation_df, x="Quintil de citado", y="Cantidad de trabajos", title="Trabajos por quintil de citado", color_discrete_sequence=["#b45309"])
        fig.update_layout(margin={"l": 0, "r": 0, "t": 50, "b": 0})
        st.plotly_chart(fig, width="stretch")
    else:
        st.warning("RENATI no trae por si mismo quintiles ni cantidad de citados. Esta seccion queda lista para poblarla cuando agreguemos una fuente externa de citacion.")


def render_library_table() -> None:
    st.subheader("Biblioteca")
    if not st.session_state.library:
        st.info("Todavia no hay trabajos guardados. Puedes empezar con una carga manual.")
        return
    query = st.text_input("Filtrar por titulo, autor, asesor o keyword", key="library_filter").strip().lower()
    filtered_items = []
    for item in st.session_state.library:
        haystack = " ".join([
            str(item["title"]),
            ", ".join(item["authors"]),
            ", ".join(item["advisors"]),
            ", ".join(item["keywords"]),
            str(item["institution"]),
            str(item["publication_date"]),
            str(item["publication_year"]),
        ]).lower()
        if not query or query in haystack:
            filtered_items.append(item)
    st.caption("La tabla funciona como una hoja editable: puedes cambiar celdas, marcar filas para eliminar y aplicar reemplazos rapidos al conjunto visible.")
    render_editable_grid(filtered_items, editor_key="library_editor", scope_label="Biblioteca")
    c1, c2 = st.columns([0.55, 0.45])
    with c1:
        entry_options = [item["id"] for item in filtered_items]
        if entry_options:
            selected_id = st.selectbox(
                "Selecciona un trabajo para ver detalle o editar",
                options=entry_options,
                format_func=lambda value: next((f'{item["title"]} ({item["publication_year"] or "s/f"})' for item in filtered_items if item["id"] == value), value),
            )
            if selected_id and st.button("Abrir detalle", width="stretch"):
                select_entry(selected_id)
                st.rerun()
    with c2:
        csv_content = build_csv_content(st.session_state.library)
        export_csv(st.session_state.library, EXPORT_FILE)
        st.download_button("Descargar biblioteca CSV", data=csv_content, file_name="biblioteca_renati.csv", mime="text/csv", width="stretch")


def render_detail_panel() -> None:
    st.subheader("Detalle del trabajo")
    entry = get_selected_entry()
    if not entry:
        st.info("Selecciona un trabajo desde la biblioteca para ver sus metadatos y citas.")
        return
    record = build_record_from_entry(entry)
    citations = {"APA 7": str(entry["apa"]), "BibTeX": str(entry["bibtex"])}
    left, right = st.columns([1.05, 0.95])
    with left:
        ordered_metadata = entry.get("ordered_metadata", {})
        for field in PRIMARY_DETAIL_FIELDS:
            st.write(f"**{ORDERED_METADATA_LABELS[field]}:** {ordered_metadata.get(field) or 'Sin dato'}")
        st.write(f"**Estado:** {entry['status']}")
    with right:
        for label, citation in citations.items():
            st.markdown(f"**{label}**")
            st.code(citation, language="bibtex" if label == "BibTeX" else "text")
        st.markdown("**URL**")
        st.code(str(entry.get("handle_url") or entry.get("source_url") or "Sin dato"), language="text")
        st.markdown("**Origen**")
        st.code(str(entry["source_kind"]), language="text")

    with st.expander("Editar este trabajo"):
        ordered_metadata = entry.get("ordered_metadata", {})
        with st.form("edit_entry_form"):
            title = st.text_input("Titulo", value=record.title)
            authors = st.text_input("Autores", value="; ".join(record.authors))
            advisors = st.text_input("Asesores", value="; ".join(record.advisors))
            institution = st.text_input("Institucion", value=record.institution or "")
            publication_year = st.text_input("Ano", value=record.publication_year or "")
            publication_date = st.text_input("Fecha completa", value=record.publication_date or "")
            keywords = st.text_input("Keywords", value="; ".join(record.keywords))
            handle_url = st.text_input("URL o handle", value=record.handle_url or record.source_url)
            abstract_es = st.text_area("Resumen en espanol", value=record.abstract or "")
            abstract_en = st.text_area("Abstract en ingles", value=record.abstract_en or "")
            st.markdown("**Metadata completa editable**")
            metadata_inputs = {}
            for field in PRIMARY_DETAIL_FIELDS:
                metadata_inputs[field] = st.text_area(ORDERED_METADATA_LABELS[field], value=str(ordered_metadata.get(field, "")), key=f"edit_{field}", height=120 if field == "abstract" else None)
            c1, c2 = st.columns(2)
            with c1:
                save_changes = st.form_submit_button("Guardar cambios", width="stretch")
            with c2:
                delete_current = st.form_submit_button("Eliminar trabajo", width="stretch")
        if save_changes:
            updated_record = build_record_from_form_data(title, authors, advisors, institution, publication_year, publication_date, keywords, handle_url, abstract_es, abstract_en, metadata_inputs)
            updated_entry = record_to_entry(updated_record, source_kind=str(entry["source_kind"]))
            updated_entry["id"] = st.session_state.selected_entry_id
            updated_entry["status"] = "editado"
            st.session_state.library = upsert_entry(st.session_state.library, updated_entry)
            persist_library()
            set_active_record(updated_record)
            st.success("Trabajo actualizado.")
            st.rerun()
        if delete_current:
            st.session_state.library = delete_entry(st.session_state.library, st.session_state.selected_entry_id)
            persist_library()
            st.session_state.selected_entry_id = st.session_state.library[0]["id"] if st.session_state.library else ""
            st.session_state.record = None
            st.session_state.citations = {}
            st.success("Trabajo eliminado de la biblioteca.")
            st.rerun()


def main() -> None:
    inject_styles()
    ensure_state()
    auto_refresh, refresh_seconds = render_sidebar()
    if auto_refresh:
        components.html(f"<script>window.setTimeout(function(){{window.parent.location.reload();}}, {refresh_seconds * 1000});</script>", height=0)
    render_header()
    render_metrics()
    render_capture_panel()
    if st.session_state.last_error:
        st.error(st.session_state.last_error)
    render_batch_preview()
    render_analytics_dashboard()
    render_library_table()
    render_detail_panel()
    st.caption(f"Ultima apertura de sesion: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M:%S UTC')} | Los registros se guardan en library_data.json dentro del proyecto.")


if __name__ == "__main__":
    main()






