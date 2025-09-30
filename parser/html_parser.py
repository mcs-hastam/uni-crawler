from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Sequence, Tuple
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from langdetect import DetectorFactory, LangDetectException, detect

from utils.text import normalize_whitespace

DetectorFactory.seed = 42

LOGGER = logging.getLogger(__name__)


@dataclass
class HTMLPage:
    url: str
    html: str
    title: str | None
    text: str
    headings: List[str]
    tables: List[List[List[str]]]
    links: List[Tuple[str, str]]
    language: str | None


def extract_tables(soup: BeautifulSoup) -> List[List[List[str]]]:
    tables: List[List[List[str]]] = []
    for table in soup.find_all("table"):
        rows: List[List[str]] = []
        for row in table.find_all("tr"):
            cells = [
                normalize_whitespace(cell.get_text(" ", strip=True))
                for cell in row.find_all(["td", "th"])
            ]
            if any(cells):
                rows.append(cells)
        if rows:
            tables.append(rows)
    return tables


def parse_html(url: str, html: str, base_url: str | None = None) -> HTMLPage:
    soup = BeautifulSoup(html, "lxml")
    title_tag = soup.find("title")
    title = normalize_whitespace(title_tag.get_text()) if title_tag else None
    text = normalize_whitespace(soup.get_text(" ", strip=True))
    headings: List[str] = []
    for heading in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
        headings.append(normalize_whitespace(heading.get_text(" ", strip=True)))
    tables = extract_tables(soup)

    links: List[Tuple[str, str]] = []
    for anchor in soup.find_all("a", href=True):
        href = anchor.get("href")
        if base_url:
            href = urljoin(base_url, href)
        text_label = normalize_whitespace(anchor.get_text(" ", strip=True))
        links.append((href, text_label))

    language = None
    try:
        if text and len(text.split()) >= 3:
            language = detect(text)
    except LangDetectException as exc:  # pragma: no cover - rare branch
        LOGGER.debug("Language detection failed for %s: %s", url, exc)

    return HTMLPage(
        url=url,
        html=html,
        title=title,
        text=text,
        headings=headings,
        tables=tables,
        links=links,
        language=language,
    )


def extract_text_windows(text: str, keyword: str, window: int = 120) -> Sequence[str]:
    lowered = text.lower()
    keyword_lower = keyword.lower()
    start = 0
    snippets: List[str] = []
    while True:
        index = lowered.find(keyword_lower, start)
        if index == -1:
            break
        start_window = max(index - window, 0)
        end_window = min(index + len(keyword_lower) + window, len(text))
        snippets.append(text[start_window:end_window].strip())
        start = index + len(keyword_lower)
    return snippets
