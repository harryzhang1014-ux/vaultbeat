"""Optional LLM step: title, summary, key points and tags for each item (Claude API)."""
from __future__ import annotations

import json
import os
import sys
from typing import Protocol

from .models import Item

LANG_NAMES = {"zh": "简体中文", "en": "English"}

SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "summary": {"type": "string"},
        "key_points": {"type": "array", "items": {"type": "string"}},
        "tags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "summary", "key_points", "tags"],
    "additionalProperties": False,
}

SYSTEM = (
    "You file saved social-media posts into a personal Obsidian knowledge base that several AI agents read. "
    "Write a short descriptive title (at most about 20 characters; it becomes part of a file name), "
    "a 2-4 sentence summary, up to 5 key points, and 2-5 broad topics. "
    "Topics are short noun phrases reusable across many notes (e.g. AI, 一人公司, 宏观经济, 内容运营), not one-off keywords. "
    "Only state what the post and linked pages actually say; do not invent facts or numbers."
)


class Summarizer(Protocol):
    def summarize(self, item: Item) -> None: ...


class NullSummarizer:
    """Used when no API key is configured: notes are still written, just without a summary."""

    def summarize(self, item: Item) -> None:
        return None


def _render(item: Item) -> str:
    parts = [f"Author: @{item.author} ({item.author_name})", f"Post:\n{item.text}"]
    if item.quoted_text:
        parts.append(f"Quoted post:\n{item.quoted_text}")
    for link in item.links:
        body = link.text or link.description
        parts.append(f"Linked page: {link.title} <{link.url}>\n{body}")
    return "\n\n".join(parts)


class ClaudeSummarizer:
    def __init__(self, model: str = "claude-opus-5-5", effort: str = "medium", language: str = "zh"):
        import anthropic  # optional dependency: pip install "vaultbeat[llm]"

        self.anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.model = model
        self.effort = effort
        self.language = LANG_NAMES.get(language, language)

    def summarize(self, item: Item) -> None:
        a = self.anthropic
        try:
            # Server-side fallbacks: if the model declines on policy grounds, the API
            # retries on a fallback model inside the same call.
            response = self.client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=SYSTEM + f" Write title, summary, key points and topics in {self.language}"
                " (keep established English terms such as AI as they are).",
                output_config={
                    "effort": self.effort,
                    "format": {"type": "json_schema", "schema": SCHEMA},
                },
                messages=[{"role": "user", "content": _render(item)}],
            )
        except a.RateLimitError:
            print(f"summarize: rate limited on {item.id}, leaving raw", file=sys.stderr)
            return
        except a.APIStatusError as e:
            print(f"summarize: API error {e.status_code} on {item.id}, leaving raw", file=sys.stderr)
            return
        except a.APIConnectionError:
            print(f"summarize: network error on {item.id}, leaving raw", file=sys.stderr)
            return

        if response.stop_reason in ("refusal", "max_tokens"):
            print(f"summarize: stop_reason={response.stop_reason} on {item.id}, leaving raw", file=sys.stderr)
            return
        text = next((b.text for b in response.content if b.type == "text"), "")
        data = json.loads(text)
        item.title = data["title"].strip()
        item.summary = data["summary"].strip()
        item.key_points = [p.strip() for p in data["key_points"] if p.strip()]
        item.tags = list(dict.fromkeys(t.strip() for t in data["tags"] if t.strip()))


def build_summarizer(cfg: dict) -> Summarizer:
    s = cfg.get("summarize", {})
    if not s.get("enabled", True) or not os.environ.get("ANTHROPIC_API_KEY"):
        return NullSummarizer()
    try:
        return ClaudeSummarizer(s.get("model", "claude-opus-5-5"), s.get("effort", "medium"), s.get("language", "zh"))
    except ImportError:
        print('summarize: anthropic not installed (pip install "vaultbeat[llm]"); skipping', file=sys.stderr)
        return NullSummarizer()
