from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
import re
from typing import Iterable
from urllib.parse import quote, urlparse

import requests
from bs4 import BeautifulSoup


RENATI_BASE_URL = "https://renati.sunedu.gob.pe"
DEFAULT_TIMEOUT = 20
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


@dataclass
class RenatiRecord:
    source_url: str
    title: str
    authors: list[str] = field(default_factory=list)
    advisors: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    institution: str | None = None
    publication_year: str | None = None
    publication_date: str | None = None
    handle_url: str | None = None
    abstract: str | None = None
    abstract_en: str | None = None
    ordered_metadata: dict[str, str] = field(default_factory=dict)
    raw_metadata: dict[str, list[str]] = field(default_factory=dict)
    fetched_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class RenatiClient:
    def __init__(self, timeout: int = DEFAULT_TIMEOUT) -> None:
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})

    def fetch_record(self, handle_or_url: str) -> RenatiRecord:
        canonical_url = normalize_renati_input(handle_or_url)
        metadata_url = ensure_full_metadata_url(canonical_url)
        response = self.session.get(metadata_url, timeout=self.timeout)
        response.raise_for_status()
        ensure_not_bot_challenge(response.text, canonical_url)
        return parse_renati_page(response.text, canonical_url)

    def search_candidates(self, query: str, limit: int = 8) -> list[dict[str, str]]:
        """
        RENATI usa páginas DSpace con URLs variables por colección. Como un punto de
        partida pragmático, hacemos una búsqueda en Bing acotada al dominio RENATI.
        """
        query = query.strip()
        if not query:
            return []

        bing_url = (
            "https://www.bing.com/search?q="
            + quote(f"site:renati.sunedu.gob.pe/handle/renati {query}")
        )
        response = self.session.get(bing_url, timeout=self.timeout)
        response.raise_for_status()
        ensure_not_bot_challenge(response.text, bing_url)
        soup = BeautifulSoup(response.text, "lxml")

        candidates: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in soup.select("li.b_algo h2 a"):
            href = item.get("href", "").strip()
            title = clean_spaces(item.get_text(" ", strip=True))
            if "/handle/renati/" not in href or href in seen:
                continue
            seen.add(href)
            candidates.append({"title": title or href, "url": href})
            if len(candidates) >= limit:
                break
        return candidates


def normalize_renati_input(value: str) -> str:
    text = value.strip()
    if not text:
        raise ValueError("Ingresa un handle o URL de RENATI.")

    if text.startswith("http://") or text.startswith("https://"):
        return text

    if text.startswith("renati/"):
        return f"{RENATI_BASE_URL}/handle/{text}"

    if text.isdigit():
        return f"{RENATI_BASE_URL}/handle/renati/{text}"

    if text.startswith("/handle/renati/"):
        return f"{RENATI_BASE_URL}{text}"

    raise ValueError("No pude interpretar ese valor como un handle de RENATI.")


def ensure_full_metadata_url(url: str) -> str:
    parsed = urlparse(url)
    base = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    if "/item/" in parsed.path:
        return url
    if parsed.query == "mode=full" or parsed.query.endswith("&mode=full"):
        return url
    if parsed.query:
        return f"{base}?{parsed.query}&mode=full"
    return f"{base}?mode=full"


def parse_renati_page(html: str, source_url: str) -> RenatiRecord:
    soup = BeautifulSoup(html, "lxml")
    metadata = extract_metadata(soup)
    labeled_fields = extract_labeled_fields(soup)

    title = first_value(
        metadata,
        [
            "dc.title",
            "dc.title.alternative",
        ],
    ) or labeled_fields.get("title") or infer_title_from_page(soup)
    if not title:
        raise ValueError("No pude extraer el titulo del registro RENATI.")

    authors = metadata_values(metadata, ["dc.contributor.author"]) or extract_author_fields(labeled_fields) or split_people_field(
        labeled_fields.get("authors(s)") or labeled_fields.get("authors")
    )
    advisors = metadata_values(metadata, ["dc.contributor.advisor"]) or split_people_field(
        labeled_fields.get("advisor(s)") or labeled_fields.get("advisors")
    )
    keywords = split_keywords(
        metadata_values(metadata, ["dc.subject", "dc.subject.other"])
    ) or split_keywords_from_text(labeled_fields.get("keywords"))
    institution = first_value(metadata, ["dc.publisher", "dc.publisher.none"]) or labeled_fields.get("institution")
    publication_date = first_value(metadata, ["dc.date.issued", "dc.date.created"]) or labeled_fields.get("issue date") or labeled_fields.get("publishdate")
    publication_year = extract_year(publication_date)
    handle_url = first_value(metadata, ["dc.identifier.uri"]) or labeled_fields.get("link to repository") or labeled_fields.get("url")
    abstract = first_value(metadata, ["dc.description.abstract"]) or labeled_fields.get("abstract") or labeled_fields.get("description")
    abstract_en = first_value(
        metadata,
        ["dc.description.abstractenglish", "dc.description.abstract.en"],
    ) or labeled_fields.get("abstract en") or labeled_fields.get("abstract english")
    ordered_metadata = build_ordered_metadata(
        metadata=metadata,
        labeled_fields=labeled_fields,
        source_url=source_url,
        title=title,
        authors=authors,
        advisors=advisors,
        keywords=keywords,
        institution=institution,
        publication_date=publication_date,
        handle_url=handle_url,
        abstract=abstract,
    )

    return RenatiRecord(
        source_url=source_url,
        title=title,
        authors=authors,
        advisors=advisors,
        keywords=keywords,
        institution=institution,
        publication_year=publication_year,
        publication_date=publication_date,
        handle_url=handle_url,
        abstract=abstract,
        abstract_en=abstract_en,
        ordered_metadata=ordered_metadata,
        raw_metadata=metadata,
    )


def ensure_not_bot_challenge(html: str, source_url: str) -> None:
    lowered = html.lower()
    bot_markers = [
        "making sure you're not a bot",
        "making sure youre not a bot",
        "verify you are human",
        "verifica que eres humano",
        "cf-challenge",
        "cloudflare",
        "captcha",
    ]
    if any(marker in lowered for marker in bot_markers):
        raise ValueError(
            "RENATI o la búsqueda activó una protección anti-bots para esta consulta. "
            "La lectura automática con requests no puede continuar por ahora. "
            f"Fuente detectada: {source_url}"
        )


def extract_metadata(soup: BeautifulSoup) -> dict[str, list[str]]:
    metadata: dict[str, list[str]] = {}

    for row in soup.select("table tr"):
        cells = row.find_all(["td", "th"])
        if len(cells) < 2:
            continue
        key = clean_spaces(cells[0].get_text(" ", strip=True)).lower()
        values = extract_cell_values(cells[1])
        if key.startswith("dc.") and values:
            metadata.setdefault(key, []).extend(values)

    for dt in soup.select("dt"):
        dd = dt.find_next_sibling("dd")
        if dd is None:
            continue
        key = clean_spaces(dt.get_text(" ", strip=True)).lower()
        values = extract_cell_values(dd)
        if key.startswith("dc.") and values:
            metadata.setdefault(key, []).extend(values)

    # Fallback for RENATI item pages where metadata is rendered as stacked text blocks
    # rather than table rows or definition lists.
    line_metadata = extract_metadata_from_text_blocks(soup.get_text("\n", strip=True))
    for key, values in line_metadata.items():
        metadata.setdefault(key, []).extend(values)

    normalized_metadata: dict[str, list[str]] = {}
    for key, values in metadata.items():
        normalized_metadata[key] = dedupe_preserving_order(values)

    return normalized_metadata


def extract_labeled_fields(soup: BeautifulSoup) -> dict[str, str]:
    fields: dict[str, str] = {}

    for row in soup.select("tr"):
        cells = row.find_all(["td", "th"])
        if len(cells) < 2:
            continue
        key = normalize_label(cells[0].get_text(" ", strip=True))
        value = clean_spaces(cells[1].get_text(" ", strip=True))
        if key and value and not key.startswith("dc."):
            fields.setdefault(key, value)

    for dt in soup.select("dt"):
        dd = dt.find_next_sibling("dd")
        if dd is None:
            continue
        key = normalize_label(dt.get_text(" ", strip=True))
        value = clean_spaces(dd.get_text(" ", strip=True))
        if key and value and not key.startswith("dc."):
            fields.setdefault(key, value)

    text_nodes = soup.find_all(["div", "p", "li", "span"])
    for node in text_nodes:
        text = clean_spaces(node.get_text(" ", strip=True))
        if ":" not in text:
            continue
        left, right = text.split(":", 1)
        key = normalize_label(left)
        value = clean_spaces(right)
        if key in {
            "title",
            "authors(s)",
            "authors",
            "author",
            "author2",
            "author3",
            "advisor(s)",
            "advisors",
            "keywords",
            "issue date",
            "publishdate",
            "institution",
            "discipline",
            "grade or title grantor",
            "grade or title",
            "juror",
            "abstract",
            "abstract en",
            "abstract english",
            "description",
            "link to repository",
            "url",
        } and value:
            fields.setdefault(key, value)

    return fields


def infer_title_from_page(soup: BeautifulSoup) -> str | None:
    selectors = [
        "meta[property='og:title']",
        "h2[itemprop='name']",
        "h1",
        "title",
    ]
    for selector in selectors:
        node = soup.select_one(selector)
        if not node:
            continue
        value = node.get("content") if node.name == "meta" else node.get_text(" ", strip=True)
        value = clean_spaces(value or "")
        if value:
            return value
    return None


def metadata_values(
    metadata: dict[str, list[str]],
    keys: Iterable[str],
) -> list[str]:
    values: list[str] = []
    for key in keys:
        normalized_key = key.lower()
        for metadata_key, metadata_list in metadata.items():
            if metadata_key == normalized_key or metadata_key.startswith(f"{normalized_key}."):
                values.extend(metadata_list)
    return dedupe_preserving_order(v for v in values if v)


def first_value(metadata: dict[str, list[str]], keys: Iterable[str]) -> str | None:
    values = metadata_values(metadata, keys)
    return values[0] if values else None


def split_keywords(values: list[str]) -> list[str]:
    keywords: list[str] = []
    for raw in values:
        parts = [clean_spaces(part) for part in raw.replace("|", ";").split(";")]
        keywords.extend(part for part in parts if part)
    return dedupe_preserving_order(keywords)


def split_keywords_from_text(value: str | None) -> list[str]:
    if not value:
        return []
    normalized = value.replace(";", "|").replace(" -- ", "|")
    return dedupe_preserving_order(
        clean_spaces(part) for part in normalized.split("|") if clean_spaces(part)
    )


def split_people_field(value: str | None) -> list[str]:
    if not value:
        return []
    normalized = value.replace(";", "|")
    return dedupe_preserving_order(
        clean_spaces(part) for part in normalized.split("|") if clean_spaces(part)
    )


def extract_author_fields(fields: dict[str, str]) -> list[str]:
    author_values: list[str] = []
    for key, value in fields.items():
        if key == "author" or key.startswith("author"):
            author_values.extend(split_people_field(value))
    return dedupe_preserving_order(author_values)


def build_ordered_metadata(
    metadata: dict[str, list[str]],
    labeled_fields: dict[str, str],
    source_url: str,
    title: str,
    authors: list[str],
    advisors: list[str],
    keywords: list[str],
    institution: str | None,
    publication_date: str | None,
    handle_url: str | None,
    abstract: str | None,
) -> dict[str, str]:
    field_map = {
        "grado": join_values(metadata_values(metadata, ["thesis.degree.name"])) or labeled_fields.get("grade or title", ""),
        "universidad/facultad": join_values(metadata_values(metadata, ["thesis.degree.grantor"])) or labeled_fields.get("grade or title grantor", ""),
        "disciplina": join_values(metadata_values(metadata, ["thesis.degree.discipline"])) or labeled_fields.get("discipline", ""),
        "nivel": join_values(metadata_values(metadata, ["renati.level"])),
        "jurado": join_values(metadata_values(metadata, ["renati.juror"])) or labeled_fields.get("juror", ""),
        "universidad": join_values(metadata_values(metadata, ["renati.identifier.name"])) or institution or labeled_fields.get("institution", ""),
        "autor(dni)": join_values(metadata_values(metadata, ["renati.author.dni"])),
        "tipo de trabajo": join_values(metadata_values(metadata, ["dc.type"])),
        "titulo del trabajo": title or "",
        "topico o tema": join_values(keywords) or join_values(metadata_values(metadata, ["dc.subject"])) or labeled_fields.get("keywords", ""),
        "fuente": join_values(metadata_values(metadata, ["dc.source"])),
        "permisos": join_values(metadata_values(metadata, ["dc.rights"])),
        "pais de publicacion": join_values(metadata_values(metadata, ["dc.publisher.country"])),
        "lenguaje": join_values(metadata_values(metadata, ["dc.language.iso"])),
        "handle": handle_url or source_url,
        "formato": join_values(metadata_values(metadata, ["dc.format"])),
        "abstract": abstract or "",
        "fecha de publicacion": publication_date or "",
        "fecha disponible": join_values(metadata_values(metadata, ["dc.date.available"])),
        "autores": join_values(authors),
        "asesor/tutor": join_values(advisors),
    }
    return field_map


def join_values(values: list[str] | tuple[str, ...] | None) -> str:
    if not values:
        return ""
    return " | ".join(clean_spaces(value) for value in values if clean_spaces(value))


def extract_cell_values(node) -> list[str]:
    joined = node.get_text(" | ", strip=True)
    if not joined:
        return []
    raw_parts = [clean_spaces(part) for part in joined.split("|")]
    return dedupe_preserving_order(part for part in raw_parts if part)


def extract_year(value: str | None) -> str | None:
    if not value:
        return None
    for chunk in value.replace("/", "-").split("-"):
        if len(chunk) == 4 and chunk.isdigit():
            return chunk
    for token in value.split():
        if len(token) == 4 and token.isdigit():
            return token
    return None


def dedupe_preserving_order(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        normalized = clean_spaces(value)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
    return result


def clean_spaces(value: str) -> str:
    return " ".join(value.split())


def normalize_label(value: str) -> str:
    return clean_spaces(value).strip(":").lower()


def extract_metadata_from_text_blocks(text: str) -> dict[str, list[str]]:
    metadata: dict[str, list[str]] = {}
    lines = [clean_spaces(line) for line in text.splitlines()]
    lines = [line for line in lines if line]
    current_key: str | None = None
    current_values: list[str] = []
    metadata_pattern = re.compile(r"^(?:dc|thesis|renati)\.[a-z0-9_.-]+$", re.IGNORECASE)

    def flush() -> None:
        nonlocal current_key, current_values
        if current_key and current_values:
            metadata.setdefault(current_key.lower(), []).extend(
                dedupe_preserving_order(current_values)
            )
        current_key = None
        current_values = []

    for line in lines:
        lowered = line.lower()
        if metadata_pattern.match(lowered):
            flush()
            current_key = lowered
            continue

        if current_key is None:
            continue

        if lowered in {
            "ficha bibliográfica",
            "ficha bibliografica",
            "metadata completa",
            "citaciones",
            "citas bibliográficas",
            "citas bibliograficas",
        }:
            continue

        current_values.append(line)

    flush()
    return metadata
