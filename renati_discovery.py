from __future__ import annotations

from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from renati_client import USER_AGENT, clean_spaces


class RenatiDiscoveryClient:
    def __init__(self, timeout: int = 20) -> None:
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})

    def discover_item_urls(
        self,
        collection_urls: list[str],
        max_pages_per_collection: int = 2,
    ) -> list[str]:
        discovered: list[str] = []
        seen: set[str] = set()
        for collection_url in collection_urls:
            for item_url in self._discover_from_collection(collection_url, max_pages_per_collection):
                normalized = item_url.strip()
                if not normalized or normalized in seen:
                    continue
                seen.add(normalized)
                discovered.append(normalized)
        return discovered

    def _discover_from_collection(self, collection_url: str, max_pages: int) -> list[str]:
        current_url = collection_url
        urls: list[str] = []
        pages_read = 0

        while current_url and pages_read < max_pages:
            response = self.session.get(current_url, timeout=self.timeout)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "lxml")
            urls.extend(self._extract_item_urls(soup, current_url))
            current_url = self._next_page_url(soup, current_url)
            pages_read += 1

        return urls

    def _extract_item_urls(self, soup: BeautifulSoup, base_url: str) -> list[str]:
        urls: list[str] = []
        for anchor in soup.select("a[href]"):
            href = clean_spaces(anchor.get("href", ""))
            if not href:
                continue
            if "/handle/renati/" not in href and "/item/" not in href:
                continue
            full_url = urljoin(base_url, href)
            if "?mode=full" in full_url:
                full_url = full_url.split("?mode=full", 1)[0]
            urls.append(full_url)
        return urls

    def _next_page_url(self, soup: BeautifulSoup, base_url: str) -> str | None:
        for anchor in soup.select("a[href]"):
            text = clean_spaces(anchor.get_text(" ", strip=True)).lower()
            if text in {"next", "siguiente", ">"}:
                return urljoin(base_url, anchor.get("href", ""))
        return None
