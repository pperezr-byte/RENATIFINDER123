from __future__ import annotations

import re

from renati_client import RenatiRecord


def build_citations(record: RenatiRecord) -> dict[str, str]:
    return {
        "APA 7": format_apa7(record),
        "Vancouver": format_vancouver(record),
        "BibTeX": format_bibtex(record),
    }


def format_apa7(record: RenatiRecord) -> str:
    author_text = format_authors_apa(record.authors) or "[Autor no identificado]"
    year_text = record.publication_year or "s. f."
    institution = record.institution or "Institución no identificada"
    url = record.handle_url or record.source_url
    return f"{author_text} ({year_text}). {record.title} [{institution}]. {url}"


def format_vancouver(record: RenatiRecord) -> str:
    author_text = format_authors_vancouver(record.authors) or "[Autor no identificado]"
    year_text = record.publication_year or "s. f."
    institution = record.institution or "Institución no identificada"
    url = record.handle_url or record.source_url
    return f"{author_text}. {record.title} [Tesis]. PE: {institution}; {year_text}. Disponible en: {url}"


def format_bibtex(record: RenatiRecord) -> str:
    key_author = bibtex_key_author(record.authors)
    key_year = record.publication_year or "nd"
    citation_key = f"{key_author}{key_year}"
    authors = " and ".join(normalize_person_name(author) for author in record.authors) or "Unknown"
    publisher = escape_bibtex(record.institution or "Institucion no identificada")
    title = escape_bibtex(record.title)
    url = escape_bibtex(record.handle_url or record.source_url)
    year = escape_bibtex(record.publication_year or "")
    return (
        f"@misc{{{citation_key},\n"
        f"  title = {{{title}}},\n"
        f"  author = {{{authors}}},\n"
        f"  publisher = {{{publisher}}},\n"
        f"  year = {{{year}}},\n"
        f"  url = {{{url}}}\n"
        f"}}"
    )


def format_authors_apa(authors: list[str]) -> str:
    if not authors:
        return ""
    if len(authors) == 1:
        return shorten_author_apa(authors[0])
    if len(authors) <= 20:
        return ", ".join(shorten_author_apa(author) for author in authors[:-1]) + ", & " + shorten_author_apa(authors[-1])
    return ", ".join(shorten_author_apa(author) for author in authors[:19]) + ", ... " + shorten_author_apa(authors[-1])


def format_authors_vancouver(authors: list[str]) -> str:
    if not authors:
        return ""
    return ", ".join(shorten_author_vancouver(author) for author in authors[:6])


def shorten_author_apa(author: str) -> str:
    pieces = [piece.strip() for piece in author.split(",")]
    if len(pieces) == 2:
        last_name, given_names = pieces
    else:
        tokens = author.split()
        last_name = tokens[-1] if tokens else author
        given_names = " ".join(tokens[:-1])
    initials = " ".join(f"{name[0]}." for name in given_names.split() if name)
    return f"{last_name}, {initials}".strip().rstrip(",")


def shorten_author_vancouver(author: str) -> str:
    pieces = [piece.strip() for piece in author.split(",")]
    if len(pieces) == 2:
        last_name, given_names = pieces
    else:
        tokens = author.split()
        last_name = tokens[-1] if tokens else author
        given_names = " ".join(tokens[:-1])
    initials = "".join(name[0] for name in given_names.split() if name)
    return f"{last_name} {initials}".strip()


def normalize_person_name(author: str) -> str:
    return " ".join(author.replace(",", " ").split())


def bibtex_key_author(authors: list[str]) -> str:
    if not authors:
        return "renati"
    cleaned = normalize_person_name(authors[0]).split()
    return re.sub(r"[^a-z0-9]", "", cleaned[-1].lower()) if cleaned else "renati"


def escape_bibtex(value: str) -> str:
    return value.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
