"""Web search, page extraction and optional Playwright page capture."""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests

USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/124.0 Safari/537.36'
)
HEADERS = {'User-Agent': USER_AGENT, 'Accept-Language': 'en-US,en;q=0.9'}


@dataclass
class SearchHit:
    title: str
    url: str
    snippet: str = ''

    def as_dict(self) -> dict:
        return {'title': self.title, 'url': self.url, 'snippet': self.snippet}


def _clean_url(raw: str) -> str:
    url = unescape(raw or '').strip()
    if url.startswith('//'):
        url = 'https:' + url
    parsed = urlparse(url)
    if 'duckduckgo.com' in parsed.netloc and parsed.path.startswith('/l/'):
        query = parse_qs(parsed.query)
        target = query.get('uddg') or query.get('url')
        if target:
            return target[0]
    return url


class _SearchParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hits: list[dict] = []
        self._in_title = False
        self._in_snippet = False
        self._current: dict | None = None
        self._buffer: list[str] = []
        self._snippet_buffer: list[str] = []
        self._pending_snippet = False

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = (attributes.get('class') or '').lower()
        if tag == 'a':
            href = attributes.get('href') or ''
            if 'result__a' in classes or 'result-link' in classes:
                self._in_title = True
                self._buffer = []
                self._current = {'url': _clean_url(href), 'title': '', 'snippet': ''}
            elif self._current and self._pending_snippet is False and href.startswith('http'):
                pass
        elif tag in ('td', 'div', 'a') and ('result__snippet' in classes or 'result-snippet' in classes):
            self._in_snippet = True
            self._snippet_buffer = []
        elif tag == 'a' and 'result__snippet' in classes:
            self._in_snippet = True
            self._snippet_buffer = []

    def handle_endtag(self, tag):
        if tag == 'a' and self._in_title:
            self._in_title = False
            if self._current is not None:
                self._current['title'] = re.sub(r'\s+', ' ', ' '.join(self._buffer)).strip()
                if self._current['url'] and self._current['title']:
                    self.hits.append(self._current)
                self._current = None
        if tag in ('td', 'div', 'a') and self._in_snippet:
            self._in_snippet = False
            snippet = re.sub(r'\s+', ' ', ' '.join(self._snippet_buffer)).strip()
            if self.hits and snippet:
                if not self.hits[-1]['snippet']:
                    self.hits[-1]['snippet'] = snippet
            else:
                self._pending_snippet = bool(snippet)

    def handle_data(self, data):
        if self._in_title:
            self._buffer.append(data)
        elif self._in_snippet:
            self._snippet_buffer.append(data)


class _TextParser(HTMLParser):
    SKIP = {'script', 'style', 'noscript', 'svg', 'template', 'head', 'nav', 'footer', 'aside'}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ''
        self.parts: list[str] = []
        self._skip_depth = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip_depth += 1
        elif tag == 'title':
            self._in_title = True
        elif tag in ('p', 'br', 'div', 'li', 'h1', 'h2', 'h3', 'tr'):
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip_depth:
            self._skip_depth -= 1
        elif tag == 'title':
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip_depth:
            self.parts.append(data)


def web_search(query: str, *, limit: int = 5) -> list[SearchHit]:
    text = str(query or '').strip()
    if not text:
        return []
    endpoints = [
        ('https://html.duckduckgo.com/html/', {'q': text}),
        ('https://lite.duckduckgo.com/lite/', {'q': text}),
    ]
    for endpoint, params in endpoints:
        try:
            response = requests.get(endpoint, params=params, headers=HEADERS, timeout=12)
            response.raise_for_status()
        except requests.RequestException:
            continue
        parser = _SearchParser()
        try:
            parser.feed(response.text)
        except Exception:
            continue
        hits: list[SearchHit] = []
        seen: set[str] = set()
        for item in parser.hits:
            url = item['url']
            if not url.startswith('http') or 'duckduckgo.com' in url or url in seen:
                continue
            seen.add(url)
            hits.append(SearchHit(item['title'][:180], url, item['snippet'][:400]))
            if len(hits) >= limit:
                break
        if hits:
            return hits
    return []


def fetch_page(url: str, *, limit: int = 15000) -> dict:
    if not str(url).startswith(('http://', 'https://')):
        raise ValueError('Only http(s) URLs are supported.')
    response = requests.get(url, headers=HEADERS, timeout=20)
    response.raise_for_status()
    content_type = response.headers.get('content-type', '')
    if 'html' not in content_type and 'text' not in content_type:
        raise ValueError(f'Unsupported content type: {content_type or "unknown"}')
    parser = _TextParser()
    parser.feed(response.text)
    text = re.sub(r'[ \t]+', ' ', '\n'.join(parser.parts))
    text = re.sub(r'\n{3,}', '\n\n', text).strip()[:limit]
    return {
        'url': response.url,
        'title': re.sub(r'\s+', ' ', parser.title).strip()[:200],
        'text': text,
        'status': response.status_code,
    }


def extract_links(url: str, *, limit: int = 30) -> list[dict]:
    response = requests.get(url, headers=HEADERS, timeout=15)
    response.raise_for_status()

    class _Links(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.items: list[dict] = []
            self._href = None
            self._text: list[str] = []

        def handle_starttag(self, tag, attrs):
            if tag == 'a':
                self._href = dict(attrs).get('href') or ''
                self._text = []

        def handle_endtag(self, tag):
            if tag == 'a' and self._href:
                label = re.sub(r'\s+', ' ', ' '.join(self._text)).strip()
                if label and self._href.startswith(('http', '/')):
                    self.items.append({'text': label[:120], 'href': self._href})
                self._href = None

        def handle_data(self, data):
            if self._href is not None:
                self._text.append(data)

    parser = _Links()
    parser.feed(response.text)
    return parser.items[:limit]


def playwright_available() -> bool:
    try:
        import playwright  # noqa: F401
        return True
    except ImportError:
        return False


def screenshot_page(url: str, path: str | Path) -> Path:
    from playwright.sync_api import sync_playwright

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(channel='chrome', headless=True)
        except Exception:
            browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 900})
        page.goto(url, wait_until='domcontentloaded', timeout=30000)
        page.screenshot(path=str(target), full_page=True)
        browser.close()
    return target
