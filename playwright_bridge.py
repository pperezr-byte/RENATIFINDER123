from __future__ import annotations

import argparse
import json
import time
from urllib.parse import quote_plus
from pathlib import Path

from playwright.sync_api import sync_playwright

from renati_client import (
    ensure_full_metadata_url,
    ensure_not_bot_challenge,
    normalize_renati_input,
    parse_renati_page,
)


SESSION_FILE = Path("renati_storage_state.json")


def bootstrap_session(target: str, timeout_ms: int, headed: bool) -> dict[str, object]:
    canonical_url = ensure_full_metadata_url(normalize_renati_input(target))
    with _browser_page(headed=headed, use_storage=False) as page:
        page.goto(canonical_url, wait_until="domcontentloaded", timeout=timeout_ms)
        open_full_metadata_if_present(page)
        _wait_until_ready(page, timeout_ms / 1000)
        page.context.storage_state(path=str(SESSION_FILE))
    return {"ok": True, "session_file": str(SESSION_FILE)}


def fetch_record(target: str, timeout_ms: int, headed: bool) -> dict[str, object]:
    canonical_url = normalize_renati_input(target)
    metadata_url = ensure_full_metadata_url(canonical_url)
    with _browser_page(headed=headed, use_storage=SESSION_FILE.exists()) as page:
        page.goto(metadata_url, wait_until="domcontentloaded", timeout=timeout_ms)
        open_full_metadata_if_present(page)
        _wait_until_ready(page, timeout_ms / 1000)
        html = page.content()
        page.context.storage_state(path=str(SESSION_FILE))
    ensure_not_bot_challenge(html, canonical_url)
    record = parse_renati_page(html, canonical_url)
    return {
        "ok": True,
        "record": {
            "source_url": record.source_url,
            "title": record.title,
            "authors": record.authors,
            "advisors": record.advisors,
            "keywords": record.keywords,
            "institution": record.institution,
            "publication_year": record.publication_year,
            "publication_date": record.publication_date,
            "handle_url": record.handle_url,
            "abstract": record.abstract,
            "abstract_en": record.abstract_en,
            "ordered_metadata": record.ordered_metadata,
            "raw_metadata": record.raw_metadata,
        },
    }


def search_items(target: str, timeout_ms: int, headed: bool, max_pages: int) -> dict[str, object]:
    query = target.strip()
    if not query:
        raise ValueError("La busqueda en RENATI requiere una palabra clave.")

    with _browser_page(headed=headed, use_storage=SESSION_FILE.exists()) as page:
        urls = search_inside_renati(page, query, max_pages, timeout_ms)
        if not urls:
            urls = search_with_bing_fallback(page, query, max_pages, timeout_ms)
        page.context.storage_state(path=str(SESSION_FILE))

    return {
        "ok": True,
        "query": query,
        "item_urls": urls,
    }


def _wait_until_ready(page, timeout_seconds: float) -> None:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        page.wait_for_load_state("domcontentloaded")
        html = page.content()
        try:
            ensure_not_bot_challenge(html, page.url)
        except ValueError:
            time.sleep(2)
            continue
        if _has_metadata_signals(html):
            return
        time.sleep(2)

    raise ValueError(
        "No se pudo confirmar una sesion util dentro del tiempo de espera. "
        "Completa la verificacion humana si aparece y vuelve a intentar."
    )


def _has_metadata_signals(html: str) -> bool:
    lowered = html.lower()
    return (
        "dc.title" in lowered
        or "dc.contributor.author" in lowered
        or "dc.description.abstract" in lowered
        or "metadata completa" in lowered
    )


def open_full_metadata_if_present(page) -> None:
    possible_selectors = [
        "text=Metadata completa",
        "button:has-text('Metadata completa')",
        "[role='tab']:has-text('Metadata completa')",
    ]
    for selector in possible_selectors:
        try:
            locator = page.locator(selector).first
            if locator.count() > 0:
                locator.click(timeout=5000)
                page.wait_for_timeout(1200)
                return
        except Exception:
            continue


def perform_search(page, query: str, timeout_ms: int) -> None:
    selectors = [
        "input[type='search']",
        "input[name='query']",
        "input[placeholder*='Buscar' i]",
        "input[placeholder*='search' i]",
    ]
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            if locator.count() == 0:
                continue
            locator.fill(query)
            locator.press("Enter")
            page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
            return
        except Exception:
            continue
    raise ValueError("No pude encontrar el cuadro de busqueda de RENATI.")


def search_inside_renati(page, query: str, max_pages: int, timeout_ms: int) -> list[str]:
    direct_urls = [
        f"https://renati.sunedu.gob.pe/search?query={quote_plus(query)}",
        f"https://renati.sunedu.gob.pe/search?spc.page=1&query={quote_plus(query)}",
        f"https://renati.sunedu.gob.pe/discover?query={quote_plus(query)}",
        f"https://renati.sunedu.gob.pe/simple-search?query={quote_plus(query)}",
    ]

    for url in direct_urls:
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            page.wait_for_timeout(1500)
            if is_error_page(page):
                continue
            urls = collect_item_urls_from_results(page, max_pages, timeout_ms)
            if urls:
                return urls
        except Exception:
            continue

    try:
        page.goto("https://renati.sunedu.gob.pe/", wait_until="domcontentloaded", timeout=timeout_ms)
        if is_error_page(page):
            return []
        open_full_metadata_if_present(page)
        perform_search(page, query, timeout_ms)
        page.wait_for_timeout(1500)
        if is_error_page(page):
            return []
        urls = collect_item_urls_from_results(page, max_pages, timeout_ms)
        if urls:
            return urls
    except Exception:
        pass

    return []


def search_with_bing_fallback(page, query: str, max_pages: int, timeout_ms: int) -> list[str]:
    search_url = (
        "https://www.bing.com/search?q="
        + quote_plus(f'site:renati.sunedu.gob.pe ("{query}")')
    )
    page.goto(search_url, wait_until="domcontentloaded", timeout=timeout_ms)
    page.wait_for_timeout(1200)
    return collect_item_urls_from_results(page, max_pages, timeout_ms)


def is_error_page(page) -> bool:
    try:
        content = page.content().lower()
    except Exception:
        return False
    error_markers = [
        "there was an unexpected error",
        "status=404",
        "not found",
        "access denied",
        "error code",
        "oh noes!",
    ]
    return any(marker in content for marker in error_markers)


def collect_item_urls(page) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()
    anchors = page.locator("a[href]").all()
    for anchor in anchors:
        try:
            href = (anchor.get_attribute("href") or "").strip()
        except Exception:
            href = ""
        if not href:
            continue
        if "/item/" not in href and "/handle/renati/" not in href:
            continue
        if href.startswith("/"):
            href = f"https://renati.sunedu.gob.pe{href}"
        if "/handle/renati/" in href and "?mode=full" in href:
            href = href.split("?mode=full", 1)[0]
        if href in seen:
            continue
        seen.add(href)
        urls.append(href)
    return urls


def collect_item_urls_from_results(page, max_pages: int, timeout_ms: int) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()
    pages_read = 0
    while pages_read < max_pages:
        for href in collect_item_urls(page):
            if href not in seen:
                seen.add(href)
                urls.append(href)
        pages_read += 1
        if pages_read >= max_pages:
            break
        if not click_next_results_page(page, timeout_ms):
            break
    return urls


def click_next_results_page(page, timeout_ms: int) -> bool:
    selectors = [
        "a:has-text('next')",
        "a:has-text('siguiente')",
        "[aria-label='Next']",
        "[aria-label='Siguiente']",
    ]
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            if locator.count() == 0:
                continue
            locator.click(timeout=5000)
            page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
            page.wait_for_timeout(1200)
            return True
        except Exception:
            continue
    return False


class _browser_page:
    def __init__(self, headed: bool, use_storage: bool) -> None:
        self.headed = headed
        self.use_storage = use_storage
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None

    def __enter__(self):
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(headless=not self.headed)
        context_kwargs = {"viewport": {"width": 1440, "height": 960}}
        if self.use_storage and SESSION_FILE.exists():
            context_kwargs["storage_state"] = str(SESSION_FILE)
        self.context = self.browser.new_context(**context_kwargs)
        self.page = self.context.new_page()
        return self.page

    def __exit__(self, exc_type, exc, tb):
        if self.context:
            self.context.close()
        if self.browser:
            self.browser.close()
        if self.playwright:
            self.playwright.stop()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["bootstrap", "fetch", "search"])
    parser.add_argument("target")
    parser.add_argument("--timeout-ms", type=int, default=90000)
    parser.add_argument("--headed", type=int, choices=[0, 1], default=1)
    parser.add_argument("--max-pages", type=int, default=1)
    args = parser.parse_args()

    try:
        if args.command == "bootstrap":
            result = bootstrap_session(args.target, args.timeout_ms, bool(args.headed))
        elif args.command == "search":
            result = search_items(args.target, args.timeout_ms, bool(args.headed), args.max_pages)
        else:
            result = fetch_record(args.target, args.timeout_ms, bool(args.headed))
        print(json.dumps(result, ensure_ascii=False))
    except Exception as exc:
        raise SystemExit(str(exc))


if __name__ == "__main__":
    main()
