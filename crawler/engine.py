from __future__ import annotations

import heapq
import logging
import random
import time
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse, urldefrag
from urllib.robotparser import RobotFileParser

import requests

from parser.html_parser import HTMLPage, parse_html
from parser.pdf_parser import PDFDocument, parse_pdf
from utils.keywords import KeywordLexicon

LOGGER = logging.getLogger(__name__)


@dataclass(order=True)
class FrontierItem:
    priority: int
    depth: int
    url: str = field(compare=False)
    referer: Optional[str] = field(default=None, compare=False)


@dataclass
class FetchedPage:
    url: str
    status_code: int
    content_type: str
    html: Optional[HTMLPage] = None
    pdf: Optional[PDFDocument] = None
    raw_text: str = ""
    links: List[Tuple[str, str]] = field(default_factory=list)

    @property
    def language(self) -> Optional[str]:
        if self.html:
            return self.html.language
        if self.pdf:
            return self.pdf.language
        return None


class CrawlerEngine:
    def __init__(self, config: Dict, keyword_lexicon: KeywordLexicon) -> None:
        self.config = config
        self.keyword_lexicon = keyword_lexicon
        self.session = requests.Session()
        user_agent = self.config.get("crawler", {}).get("user_agent", "UniCrawler/1.0")
        self.session.headers["User-Agent"] = user_agent
        self._robots_cache: Dict[str, RobotFileParser] = {}
        self._last_request: Dict[str, float] = {}

    def crawl(self, base_url: str) -> List[FetchedPage]:
        crawler_cfg = self.config.get("crawler", {})
        max_depth = crawler_cfg.get("max_depth", 5)
        max_pages = crawler_cfg.get("max_pages", 200)
        respect_robots = crawler_cfg.get("respect_robots", True)
        allowed_domains = self._allowed_domains(base_url, crawler_cfg)
        disallowed_extensions = set(crawler_cfg.get("disallowed_extensions", []))
        fetched_pages: List[FetchedPage] = []
        visited: Set[str] = set()

        frontier: List[FrontierItem] = []
        start_url = self._normalize_url(base_url)
        heapq.heappush(frontier, FrontierItem(priority=0, depth=0, url=start_url))

        if crawler_cfg.get("use_sitemaps", False):
            for url in self._discover_sitemap_urls(base_url):
                heapq.heappush(frontier, FrontierItem(priority=-5, depth=0, url=url))

        while frontier and len(fetched_pages) < max_pages:
            item = heapq.heappop(frontier)
            if item.url in visited:
                continue
            if item.depth > max_depth:
                continue
            visited.add(item.url)

            parsed = urlparse(item.url)
            if parsed.scheme not in {"http", "https"}:
                continue
            if respect_robots and not self._allowed_by_robots(item.url):
                LOGGER.debug("Disallowed by robots.txt: %s", item.url)
                continue
            if parsed.netloc not in allowed_domains:
                LOGGER.debug("Skipping %s due to domain restrictions", item.url)
                continue
            if self._is_disallowed_extension(item.url, disallowed_extensions):
                continue

            self._respect_rate_limit(parsed.netloc)
            try:
                response = self.session.get(
                    item.url, timeout=crawler_cfg.get("request_timeout", 20)
                )
            except requests.RequestException as exc:
                LOGGER.warning("Request failed for %s: %s", item.url, exc)
                continue

            content_type = response.headers.get("Content-Type", "").split(";")[0]
            text_content = ""
            html_page: Optional[HTMLPage] = None
            pdf_doc: Optional[PDFDocument] = None

            if "text/html" in content_type or (
                not content_type and response.text.strip().startswith("<")
            ):
                html_page = parse_html(item.url, response.text, base_url=item.url)
                text_content = html_page.text
                links = html_page.links
            elif "pdf" in content_type or item.url.lower().endswith(".pdf"):
                try:
                    pdf_doc = parse_pdf(item.url, response.content)
                    text_content = pdf_doc.text
                    links = []
                except (
                    RuntimeError
                ) as exc:  # pragma: no cover - depends on external libs
                    LOGGER.warning("Failed to parse PDF %s: %s", item.url, exc)
                    continue
            else:
                LOGGER.debug(
                    "Skipping non-text content %s (%s)", item.url, content_type
                )
                continue

            fetched_page = FetchedPage(
                url=item.url,
                status_code=response.status_code,
                content_type=content_type,
                html=html_page,
                pdf=pdf_doc,
                raw_text=text_content,
                links=links,
            )
            fetched_pages.append(fetched_page)

            if html_page:
                new_links = self._filter_links(
                    html_page.links, allowed_domains, crawler_cfg
                )
                for link_url, anchor_text in new_links:
                    normalized = self._normalize_url(link_url)
                    if normalized in visited:
                        continue
                    priority = -self._score_link(link_url, anchor_text, item.depth + 1)
                    heapq.heappush(
                        frontier,
                        FrontierItem(
                            priority=priority,
                            depth=item.depth + 1,
                            url=normalized,
                            referer=item.url,
                        ),
                    )
        return fetched_pages

    def _allowed_domains(self, base_url: str, crawler_cfg: Dict) -> Set[str]:
        parsed = urlparse(base_url)
        allowed = {parsed.netloc}
        allowed.update(crawler_cfg.get("allowed_subdomains", []))
        return allowed

    def _normalize_url(self, url: str) -> str:
        normalized, _fragment = urldefrag(url)
        if normalized.endswith("/"):
            return normalized[:-1]
        return normalized

    def _is_disallowed_extension(self, url: str, disallowed: Set[str]) -> bool:
        lower = url.lower()
        for ext in disallowed:
            if lower.endswith(ext.lower()):
                return True
        return False

    def _score_link(self, url: str, anchor_text: str, depth: int) -> int:
        url_score = self.keyword_lexicon.match_score(url)
        text_score = self.keyword_lexicon.match_score(anchor_text)
        depth_penalty = depth
        return url_score + text_score - depth_penalty

    def _filter_links(
        self,
        links: Iterable[Tuple[str, str]],
        allowed_domains: Set[str],
        crawler_cfg: Dict,
    ) -> List[Tuple[str, str]]:
        filtered: List[Tuple[str, str]] = []
        for href, label in links:
            if not href:
                continue
            parsed = urlparse(href)
            if parsed.scheme and parsed.scheme not in {"http", "https"}:
                continue
            domain = parsed.netloc or urlparse(crawler_cfg.get("base_url", "")).netloc
            if domain and domain not in allowed_domains:
                continue
            filtered.append((href, label))
        return filtered

    def _allowed_by_robots(self, url: str) -> bool:
        parsed = urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        if base not in self._robots_cache:
            robots_url = urljoin(base, "/robots.txt")
            parser = RobotFileParser()
            try:
                parser.set_url(robots_url)
                parser.read()
            except Exception as exc:  # pragma: no cover - network dependent
                LOGGER.debug("Failed to read robots.txt from %s: %s", robots_url, exc)
            self._robots_cache[base] = parser
        parser = self._robots_cache[base]
        user_agent = self.session.headers.get("User-Agent", "*")
        return parser.can_fetch(user_agent, url)

    def _respect_rate_limit(self, domain: str) -> None:
        crawler_cfg = self.config.get("crawler", {})
        delay = crawler_cfg.get("delay_seconds", 1.0)
        jitter = crawler_cfg.get("jitter_seconds", 0.5)
        now = time.monotonic()
        last = self._last_request.get(domain)
        wait_time = 0.0
        if last is not None:
            elapsed = now - last
            if elapsed < delay:
                wait_time = delay - elapsed
        if wait_time > 0:
            wait_time += random.uniform(0, jitter)
            time.sleep(wait_time)
        self._last_request[domain] = time.monotonic()

    def _discover_sitemap_urls(self, base_url: str) -> List[str]:
        sitemap_url = urljoin(base_url.rstrip("/"), "/sitemap.xml")
        try:
            response = self.session.get(sitemap_url, timeout=10)
        except requests.RequestException:
            return []
        if response.status_code != 200:
            return []
        urls: List[str] = []
        try:
            from xml.etree import ElementTree

            tree = ElementTree.fromstring(response.content)
            for element in tree.iter():
                if element.tag.endswith("loc") and element.text:
                    urls.append(element.text.strip())
        except Exception as exc:  # pragma: no cover - depends on XML structure
            LOGGER.debug("Failed to parse sitemap from %s: %s", sitemap_url, exc)
        return urls
