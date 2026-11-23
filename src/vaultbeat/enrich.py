"""Fetch linked pages so the note (and the agents reading it) has the article, not just a URL."""
from __future__ import annotations

import re
import sys
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx

from .models import Item

SKIP_HOSTS = {"x.com", "twitter.com", "t.co", "mobile.twitter.com"}  # login-walled
UA = "Mozilla/5.0 (compatible; vaultbeat/0.1; +https://github.com/)"


class _Extractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.description = ""
        self._in_title = False
        self._skip = 0
        self.chunks: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag in ("script", "style", "noscript", "nav", "footer", "header", "svg"):
            self._skip += 1
        elif tag == "meta":
            key = (a.get("name") or a.get("property") or "").lower()
            if key in ("description", "og:description") and not self.description:
                self.description = (a.get("content") or "").strip()
            if key == "og:title" and not self.title:
                self.title = (a.get("content") or "").strip()

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in ("script", "style", "noscript", "nav", "footer", "header", "svg") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in_title and not self.title:
            self.title = data.strip()
        elif not self._skip:
            s = data.strip()
            if s:
                self.chunks.append(s)


def extract(html: str, max_chars: int) -> tuple[str, str, str]:
    p = _Extractor()
    p.feed(html)
    text = re.sub(r"\s+", " ", " ".join(p.chunks)).strip()
    return p.title, p.description, text[:max_chars]


def enrich_items(items: list[Item], max_chars: int = 6000, client: httpx.Client | None = None) -> None:
    client = client or httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": UA})
    for item in items:
        for link in item.links:
            host = (urlparse(link.url).hostname or "").removeprefix("www.")
            if host in SKIP_HOSTS:
                continue
            try:
                r = client.get(link.url)
                if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
                    continue
                title, desc, text = extract(r.text, max_chars)
                link.title = link.title or title
                link.description = link.description or desc
                link.text = text
            except httpx.HTTPError as e:
                print(f"enrich: skip {link.url}: {e.__class__.__name__}", file=sys.stderr)
