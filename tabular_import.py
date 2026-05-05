from __future__ import annotations

from io import BytesIO, StringIO

import pandas as pd

from data_store import ORDERED_METADATA_FIELDS, normalize_entry


COLUMN_ALIASES = {
    "grado": "grado",
    "universidad/facultad": "universidad/facultad",
    "disciplina": "disciplina",
    "nivel": "nivel",
    "jurado": "jurado",
    "universidad": "universidad",
    "autor(dni)": "autor(dni)",
    "tipo de trabajo": "tipo de trabajo",
    "titulo del trabajo": "titulo del trabajo",
    "topico o tema": "topico o tema",
    "fuente": "fuente",
    "permisos": "permisos",
    "pais de publicacion": "pais de publicacion",
    "lenguaje": "lenguaje",
    "handle": "handle",
    "formato": "formato",
    "abstract": "abstract",
    "fecha de publicacion": "fecha de publicacion",
    "fecha disponible": "fecha disponible",
    "autores renati": "autores",
    "autores": "autores",
    "asesor/tutor": "asesor/tutor",
    "titulo": "titulo",
    "institucion": "institucion",
    "keywords": "keywords",
    "resumen es": "abstract_es",
    "abstract en": "abstract_en",
    "url": "url",
    "origen": "origen",
    "estado": "estado",
    "apa": "apa",
    "bibtex": "bibtex",
    "vancouver": "vancouver",
}


def parse_uploaded_table(file_name: str, file_bytes: bytes) -> list[dict[str, object]]:
    lower_name = file_name.lower()
    if lower_name.endswith('.csv'):
        df = pd.read_csv(StringIO(file_bytes.decode('utf-8-sig')))
    elif lower_name.endswith('.xlsx') or lower_name.endswith('.xls'):
        df = pd.read_excel(BytesIO(file_bytes))
    else:
        raise ValueError('Solo se admiten archivos CSV o XLSX.')

    records: list[dict[str, object]] = []
    normalized_columns = {normalize_header(column): column for column in df.columns}
    for _, row in df.fillna('').iterrows():
        ordered_metadata = {field: '' for field in ORDERED_METADATA_FIELDS}
        for header_key, field in COLUMN_ALIASES.items():
            source_column = normalized_columns.get(header_key)
            if source_column is None:
                continue
            value = clean_cell(row[source_column])
            if field in ordered_metadata:
                ordered_metadata[field] = value

        title = first_non_empty(
            ordered_metadata['titulo del trabajo'],
            clean_lookup(row, normalized_columns, 'titulo'),
        )
        source_url = first_non_empty(
            ordered_metadata['handle'],
            clean_lookup(row, normalized_columns, 'url'),
            title,
        )
        entry = {
            'id': build_entry_id_from_values(source_url, title),
            'title': title,
            'authors': split_pipe_or_comma(first_non_empty(ordered_metadata['autores'], clean_lookup(row, normalized_columns, 'autores'))),
            'advisors': split_pipe_or_comma(first_non_empty(ordered_metadata['asesor/tutor'], clean_lookup(row, normalized_columns, 'asesores'))),
            'institution': first_non_empty(ordered_metadata['universidad'], clean_lookup(row, normalized_columns, 'institucion')),
            'publication_year': extract_year_from_text(first_non_empty(ordered_metadata['fecha de publicacion'], clean_lookup(row, normalized_columns, 'fecha'))),
            'publication_date': first_non_empty(ordered_metadata['fecha de publicacion'], clean_lookup(row, normalized_columns, 'fecha')),
            'keywords': split_pipe_or_comma(first_non_empty(ordered_metadata['topico o tema'], clean_lookup(row, normalized_columns, 'keywords'))),
            'abstract_es': first_non_empty(clean_lookup(row, normalized_columns, 'resumen es'), ordered_metadata['abstract']),
            'abstract_en': clean_lookup(row, normalized_columns, 'abstract en'),
            'source_url': source_url,
            'handle_url': ordered_metadata['handle'],
            'status': first_non_empty(clean_lookup(row, normalized_columns, 'estado'), 'importado'),
            'source_kind': first_non_empty(clean_lookup(row, normalized_columns, 'origen'), 'importado-archivo'),
            'fetched_at': '',
            'ordered_metadata': ordered_metadata,
            'apa': clean_lookup(row, normalized_columns, 'apa'),
            'vancouver': clean_lookup(row, normalized_columns, 'vancouver'),
            'bibtex': clean_lookup(row, normalized_columns, 'bibtex'),
        }
        records.append(normalize_entry(entry))
    return records


def normalize_header(value: object) -> str:
    return ' '.join(str(value).strip().lower().replace('_', ' ').split())


def clean_lookup(row, normalized_columns: dict[str, object], header_key: str) -> str:
    source_column = normalized_columns.get(header_key)
    if source_column is None:
        return ''
    return clean_cell(row[source_column])


def clean_cell(value: object) -> str:
    return ' '.join(str(value).strip().split()) if str(value).strip() else ''


def first_non_empty(*values: str) -> str:
    for value in values:
        cleaned = clean_cell(value)
        if cleaned:
            return cleaned
    return ''


def split_pipe_or_comma(value: str) -> list[str]:
    if not value:
        return []
    normalized = value.replace(';', '|').replace(',', '|')
    return [item.strip() for item in normalized.split('|') if item.strip()]


def extract_year_from_text(value: str) -> str:
    for token in value.replace('/', '-').split('-'):
        token = token.strip()
        if len(token) == 4 and token.isdigit():
            return token
    return ''


def build_entry_id_from_values(source_url: str, title: str) -> str:
    base = (source_url or title or "importado").strip().lower()
    safe = "".join(char if char.isalnum() else "-" for char in base)
    compact = "-".join(part for part in safe.split("-") if part)
    return compact[:80] or "importado"

