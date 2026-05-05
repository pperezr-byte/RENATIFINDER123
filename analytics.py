from __future__ import annotations

from collections import Counter
import re


COUNTRY_DIMENSIONS = {
    "PE": ("Peru", "PER"),
    "PERU": ("Peru", "PER"),
    "PERÚ": ("Peru", "PER"),
    "US": ("Estados Unidos", "USA"),
    "USA": ("Estados Unidos", "USA"),
    "UNITED STATES": ("Estados Unidos", "USA"),
    "MX": ("Mexico", "MEX"),
    "MEXICO": ("Mexico", "MEX"),
    "CO": ("Colombia", "COL"),
    "COLOMBIA": ("Colombia", "COL"),
    "AR": ("Argentina", "ARG"),
    "ARGENTINA": ("Argentina", "ARG"),
    "CL": ("Chile", "CHL"),
    "CHILE": ("Chile", "CHL"),
    "BR": ("Brasil", "BRA"),
    "BRAZIL": ("Brasil", "BRA"),
    "BRASIL": ("Brasil", "BRA"),
    "EC": ("Ecuador", "ECU"),
    "ECUADOR": ("Ecuador", "ECU"),
    "BO": ("Bolivia", "BOL"),
    "BOLIVIA": ("Bolivia", "BOL"),
    "UY": ("Uruguay", "URY"),
    "URUGUAY": ("Uruguay", "URY"),
    "PY": ("Paraguay", "PRY"),
    "PARAGUAY": ("Paraguay", "PRY"),
    "VE": ("Venezuela", "VEN"),
    "VENEZUELA": ("Venezuela", "VEN"),
    "ES": ("Espana", "ESP"),
    "ESPANA": ("Espana", "ESP"),
    "ESPAÑA": ("Espana", "ESP"),
    "SPAIN": ("Espana", "ESP"),
    "FR": ("Francia", "FRA"),
    "FRANCE": ("Francia", "FRA"),
    "DE": ("Alemania", "DEU"),
    "GERMANY": ("Alemania", "DEU"),
    "ALEMANIA": ("Alemania", "DEU"),
    "IT": ("Italia", "ITA"),
    "ITALY": ("Italia", "ITA"),
    "ITALIA": ("Italia", "ITA"),
    "GB": ("Reino Unido", "GBR"),
    "UK": ("Reino Unido", "GBR"),
    "UNITED KINGDOM": ("Reino Unido", "GBR"),
    "CN": ("China", "CHN"),
    "CHINA": ("China", "CHN"),
    "JP": ("Japon", "JPN"),
    "JAPAN": ("Japon", "JPN"),
    "JAPON": ("Japon", "JPN"),
    "INDIA": ("India", "IND"),
    "IN": ("India", "IND"),
    "CA": ("Canada", "CAN"),
    "CANADA": ("Canada", "CAN"),
    "AU": ("Australia", "AUS"),
    "AUSTRALIA": ("Australia", "AUS"),
}


def build_geography_summary(items: list[dict[str, object]]) -> list[dict[str, object]]:
    counts = Counter()
    for item in items:
        ordered_metadata = item.get("ordered_metadata", {})
        raw_country = str(ordered_metadata.get("pais de publicacion", "")).strip()
        detected = extract_countries(raw_country)
        if not detected:
            counts[("Sin dato", "")] += 1
            continue
        for label, iso3 in detected:
            counts[(label, iso3)] += 1

    rows = []
    for (label, iso3), total in counts.most_common():
        rows.append({
            "Pais de publicacion": label,
            "ISO3": iso3,
            "Cantidad de trabajos": total,
        })
    return rows


def extract_countries(raw_country: str) -> list[tuple[str, str]]:
    if not raw_country:
        return []
    normalized = raw_country.upper().replace(';', '|').replace(',', '|').replace('/', '|')
    normalized = normalized.replace('  ', ' ')
    parts = [part.strip() for part in normalized.split('|') if part.strip()]
    detected = []
    seen = set()
    for part in parts:
        for token in re.split(r'\s+', part):
            token = token.strip()
            if not token:
                continue
            candidates = [token]
            if '_' in token:
                candidates.extend(piece for piece in token.split('_') if piece)
            for candidate in candidates:
                country = COUNTRY_DIMENSIONS.get(candidate)
                if country and country not in seen:
                    seen.add(country)
                    detected.append(country)
        joined_country = COUNTRY_DIMENSIONS.get(part)
        if joined_country and joined_country not in seen:
            seen.add(joined_country)
            detected.append(joined_country)
    return detected


def build_publication_year_summary(items: list[dict[str, object]]) -> list[dict[str, object]]:
    counts = Counter()
    for item in items:
        ordered_metadata = item.get("ordered_metadata", {})
        year = str(ordered_metadata.get("fecha de publicacion", "")).strip()
        if len(year) >= 4 and year[:4].isdigit():
            year = year[:4]
        if not year:
            year = "Sin dato"
        counts[year] += 1

    numeric_rows = []
    text_rows = []
    for year, total in counts.items():
        if year.isdigit():
            numeric_rows.append((year, total))
        else:
            text_rows.append((year, total))
    numeric_rows.sort(key=lambda item: int(item[0]))
    text_rows.sort(key=lambda item: item[0])

    rows = []
    for year, total in numeric_rows + text_rows:
        rows.append({
            "Anio de publicacion": year,
            "Cantidad de trabajos": total,
        })
    return rows


def build_citation_summary(items: list[dict[str, object]]) -> list[dict[str, object]]:
    counts = Counter()
    for item in items:
        citation_quintile = str(item.get("citation_quintile", "")).strip()
        if not citation_quintile:
            continue
        counts[citation_quintile] += 1

    rows = []
    for quintile, total in counts.most_common():
        rows.append({
            "Quintil de citado": quintile,
            "Cantidad de trabajos": total,
        })
    return rows
