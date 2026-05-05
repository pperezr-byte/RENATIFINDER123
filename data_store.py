from __future__ import annotations

import csv
import json
from io import StringIO
from datetime import UTC, datetime
from pathlib import Path

from citation_formatter import build_citations
from renati_client import RenatiRecord


DATA_FILE = Path("library_data.json")
ORDERED_METADATA_FIELDS = [
    "grado",
    "universidad/facultad",
    "disciplina",
    "nivel",
    "jurado",
    "universidad",
    "autor(dni)",
    "tipo de trabajo",
    "titulo del trabajo",
    "topico o tema",
    "fuente",
    "permisos",
    "pais de publicacion",
    "lenguaje",
    "handle",
    "formato",
    "abstract",
    "fecha de publicacion",
    "fecha disponible",
    "autores",
    "asesor/tutor",
]


def load_library() -> list[dict[str, object]]:
    if not DATA_FILE.exists():
        return []

    raw_items = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    normalized: list[dict[str, object]] = []
    for item in raw_items:
        normalized.append(normalize_entry(item))
    return normalized


def save_library(items: list[dict[str, object]]) -> None:
    DATA_FILE.write_text(
        json.dumps(items, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def record_to_entry(record: RenatiRecord, source_kind: str = "manual") -> dict[str, object]:
    citations = build_citations(record)
    entry_id = build_entry_id(record)
    return normalize_entry(
        {
            "id": entry_id,
            "title": record.title,
            "authors": record.authors,
            "advisors": record.advisors,
            "institution": record.institution or "",
            "publication_year": record.publication_year or "",
            "publication_date": record.publication_date or "",
            "keywords": record.keywords,
            "abstract_es": record.abstract or "",
            "abstract_en": record.abstract_en or "",
            "source_url": record.source_url,
            "handle_url": record.handle_url or "",
            "status": "listo",
            "source_kind": source_kind,
            "fetched_at": record.fetched_at.isoformat(),
            "ordered_metadata": {
                field: record.ordered_metadata.get(field, "")
                for field in ORDERED_METADATA_FIELDS
            },
            "apa": citations["APA 7"],
            "vancouver": citations["Vancouver"],
            "bibtex": citations["BibTeX"],
        }
    )


def normalize_entry(item: dict[str, object]) -> dict[str, object]:
    authors = [str(value).strip() for value in item.get("authors", []) if str(value).strip()]
    advisors = [str(value).strip() for value in item.get("advisors", []) if str(value).strip()]
    keywords = [str(value).strip() for value in item.get("keywords", []) if str(value).strip()]
    return {
        "id": str(item.get("id", "")).strip(),
        "title": str(item.get("title", "")).strip(),
        "authors": authors,
        "advisors": advisors,
        "institution": str(item.get("institution", "")).strip(),
        "publication_year": str(item.get("publication_year", "")).strip(),
        "publication_date": str(item.get("publication_date", "")).strip(),
        "keywords": keywords,
        "abstract_es": str(item.get("abstract_es", "")).strip(),
        "abstract_en": str(item.get("abstract_en", "")).strip(),
        "source_url": str(item.get("source_url", "")).strip(),
        "handle_url": str(item.get("handle_url", "")).strip(),
        "status": str(item.get("status", "listo")).strip() or "listo",
        "source_kind": str(item.get("source_kind", "manual")).strip() or "manual",
        "fetched_at": str(item.get("fetched_at", "")).strip(),
        "ordered_metadata": normalize_ordered_metadata(item.get("ordered_metadata", {})),
        "apa": str(item.get("apa", "")).strip(),
        "vancouver": str(item.get("vancouver", "")).strip(),
        "bibtex": str(item.get("bibtex", "")).strip(),
    }


def build_record_from_entry(entry: dict[str, object]) -> RenatiRecord:
    fetched_at = parse_datetime(str(entry.get("fetched_at", "")))
    return RenatiRecord(
        source_url=str(entry.get("source_url", "")),
        title=str(entry.get("title", "")),
        authors=list(entry.get("authors", [])),
        advisors=list(entry.get("advisors", [])),
        keywords=list(entry.get("keywords", [])),
        institution=str(entry.get("institution", "")) or None,
        publication_year=str(entry.get("publication_year", "")) or None,
        publication_date=str(entry.get("publication_date", "")) or None,
        handle_url=str(entry.get("handle_url", "")) or None,
        abstract=str(entry.get("abstract_es", "")) or None,
        abstract_en=str(entry.get("abstract_en", "")) or None,
        ordered_metadata=normalize_ordered_metadata(entry.get("ordered_metadata", {})),
        fetched_at=fetched_at,
    )


def upsert_entry(items: list[dict[str, object]], entry: dict[str, object]) -> list[dict[str, object]]:
    next_items = [item for item in items if item.get("id") != entry.get("id")]
    next_items.insert(0, normalize_entry(entry))
    return next_items


def delete_entry(items: list[dict[str, object]], entry_id: str) -> list[dict[str, object]]:
    return [item for item in items if item.get("id") != entry_id]


def build_table_rows(items: list[dict[str, object]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for item in items:
        ordered_metadata = normalize_ordered_metadata(item.get("ordered_metadata", {}))
        rows.append(
            {
                "Grado": ordered_metadata["grado"],
                "Universidad/Facultad": ordered_metadata["universidad/facultad"],
                "Disciplina": ordered_metadata["disciplina"],
                "Nivel": ordered_metadata["nivel"],
                "Jurado": ordered_metadata["jurado"],
                "Universidad": ordered_metadata["universidad"],
                "Autor(DNI)": ordered_metadata["autor(dni)"],
                "Tipo de trabajo": ordered_metadata["tipo de trabajo"],
                "Titulo del trabajo": ordered_metadata["titulo del trabajo"],
                "Topico o tema": ordered_metadata["topico o tema"],
                "Fuente": ordered_metadata["fuente"],
                "Permisos": ordered_metadata["permisos"],
                "Pais de publicacion": ordered_metadata["pais de publicacion"],
                "Lenguaje": ordered_metadata["lenguaje"],
                "Handle": ordered_metadata["handle"],
                "Formato": ordered_metadata["formato"],
                "Abstract": ordered_metadata["abstract"],
                "Fecha de publicacion": ordered_metadata["fecha de publicacion"],
                "Fecha disponible": ordered_metadata["fecha disponible"],
                "Autores RENATI": ordered_metadata["autores"],
                "Asesor/Tutor": ordered_metadata["asesor/tutor"],
                "ID": str(item["id"]),
                "Titulo": str(item["title"]),
                "Autores": ", ".join(item["authors"]),
                "Asesores": ", ".join(item["advisors"]),
                "Fecha": str(item["publication_date"] or item["publication_year"]),
                "Keywords": ", ".join(item["keywords"]),
                "Resumen ES": str(item["abstract_es"]),
                "Abstract EN": str(item["abstract_en"]),
                "APA": str(item["apa"]),
                "Vancouver": str(item["vancouver"]),
                "BibTeX": str(item["bibtex"]),
                "Institucion": str(item["institution"]),
                "URL": str(item["handle_url"] or item["source_url"]),
                "Estado": str(item["status"]),
                "Origen": str(item["source_kind"]),
            }
        )
    return rows


def export_csv(items: list[dict[str, object]], destination: Path) -> None:
    content = build_csv_content(items)
    destination.write_text(content, encoding="utf-8-sig", newline="")


def build_csv_content(items: list[dict[str, object]]) -> str:
    rows = [sanitize_row_for_csv(row) for row in build_table_rows(items)]
    fieldnames = list(rows[0].keys()) if rows else [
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
    buffer = StringIO()
    writer = csv.DictWriter(
        buffer,
        fieldnames=fieldnames,
        delimiter=";",
        quoting=csv.QUOTE_ALL,
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def build_entry_id(record: RenatiRecord) -> str:
    base = (record.handle_url or record.source_url or record.title).strip()
    safe = "".join(char.lower() if char.isalnum() else "-" for char in base)
    compact = "-".join(part for part in safe.split("-") if part)
    return compact[:80] or datetime.now(UTC).strftime("manual-%Y%m%d%H%M%S")


def parse_datetime(value: str) -> datetime:
    if not value:
        return datetime.now(UTC)
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return datetime.now(UTC)


def sanitize_row_for_csv(row: dict[str, str]) -> dict[str, str]:
    cleaned: dict[str, str] = {}
    for key, value in row.items():
        text = str(value).replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
        cleaned[key] = " ".join(text.split())
    return cleaned


def normalize_ordered_metadata(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        value = {}
    return {
        field: str(value.get(field, "")).strip()
        for field in ORDERED_METADATA_FIELDS
    }
