"""Source-agnostic item model. Every source adapter produces these."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Link:
    url: str
    title: str = ""
    description: str = ""
    text: str = ""          # extracted body text, truncated


@dataclass
class Item:
    source: str             # e.g. "x_bookmarks"
    id: str                 # stable id within the source (tweet id)
    url: str
    author: str = ""        # handle, e.g. "karpathy"
    author_name: str = ""
    created_at: str = ""    # ISO 8601 from the source
    text: str = ""
    links: list[Link] = field(default_factory=list)
    media: list[str] = field(default_factory=list)
    quoted_text: str = ""   # text of a quoted / referenced post, if any
    # filled by the summarizer
    title: str = ""
    summary: str = ""
    tags: list[str] = field(default_factory=list)
    key_points: list[str] = field(default_factory=list)
