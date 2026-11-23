"""Write items as Obsidian notes and maintain the managed section of the daily note."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import yaml

from .models import Item

_SAFE = re.compile(r"[^\w\-]+", re.UNICODE)


def _slug(s: str, fallback: str) -> str:
    s = _SAFE.sub("-", s).strip("-")
    return s[:40] or fallback


def display_title(item: Item) -> str:
    if item.title:
        return item.title
    first = item.text.strip().splitlines()[0] if item.text.strip() else item.id
    return first[:60] + ("…" if len(first) > 60 else "")


def note_relpath(item: Item, inbox_dir: str, day: date) -> str:
    return f"{inbox_dir}/{day.isoformat()}/{_slug(item.author, 'x')}-{item.id}.md"


def render_note(item: Item, day: date) -> str:
    fm = {
        "source": item.source,
        "source_id": item.id,
        "url": item.url,
        "author": f"@{item.author}" if item.author else "",
        "author_name": item.author_name,
        "posted_at": item.created_at,
        "saved_on": day.isoformat(),
        "tags": item.tags,
        "summarized": bool(item.summary),
    }
    out = ["---", yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip(), "---", ""]
    out.append(f"# {display_title(item)}\n")
    if item.summary:
        out.append(f"> {item.summary}\n")
    if item.key_points:
        out.append("## 要点\n")
        out += [f"- {p}" for p in item.key_points]
        out.append("")
    out.append("## 原文\n")
    out.append(item.text.strip() + "\n")
    out.append(f"— [@{item.author}]({item.url})\n")
    if item.quoted_text:
        out.append("## 引用\n")
        out += ["> " + line for line in item.quoted_text.strip().splitlines()]
        out.append("")
    if item.links:
        out.append("## 链接\n")
        for link in item.links:
            label = link.title or link.url
            line = f"- [{label}]({link.url})"
            if link.description:
                line += f" — {link.description}"
            out.append(line)
        out.append("")
        for link in item.links:
            if link.text:
                out.append(f"<details><summary>正文摘录：{link.title or link.url}</summary>\n\n{link.text}\n\n</details>\n")
    if item.media:
        out.append("## 媒体\n")
        out += [f"![]({u})" for u in item.media]
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def write_note(vault: Path, item: Item, inbox_dir: str, day: date) -> str:
    rel = note_relpath(item, inbox_dir, day)
    p = Path(vault) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(render_note(item, day), encoding="utf-8")
    return rel


def _markers(source: str) -> tuple[str, str]:
    return f"<!-- vaultbeat:{source}:start -->", f"<!-- vaultbeat:{source}:end -->"


def update_daily(vault: Path, daily_dir: str, day: date, source: str, heading: str, entries: list[tuple[str, Item]]) -> str:
    """Replace (or append) this source's managed block in Daily/<day>.md. Hand-written text is untouched."""
    rel = f"{daily_dir}/{day.isoformat()}.md"
    p = Path(vault) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    start, end = _markers(source)
    existing = p.read_text(encoding="utf-8") if p.exists() else f"# {day.isoformat()}\n"

    # merge with entries already in today's block so a second run the same day adds, not replaces
    old_lines: list[str] = []
    if start in existing and end in existing:
        block = existing.split(start, 1)[1].split(end, 1)[0]
        old_lines = [ln for ln in block.splitlines() if ln.startswith("- ")]

    new_lines = []
    for relpath, item in entries:
        link = relpath[:-3] if relpath.endswith(".md") else relpath
        line = f"- [[{link}|{display_title(item)}]]"
        if item.summary:
            line += f" — {item.summary.splitlines()[0][:120]}"
        if item.tags:
            line += " " + " ".join(f"#{t}" for t in item.tags[:4])
        new_lines.append(line)
    lines = list(dict.fromkeys(new_lines + old_lines))

    block = f"{start}\n## {heading}（{len(lines)}）\n\n" + "\n".join(lines) + f"\n{end}"
    if start in existing and end in existing:
        before, rest = existing.split(start, 1)
        after = rest.split(end, 1)[1]
        text = before + block + after
    else:
        text = existing.rstrip() + "\n\n" + block + "\n"
    p.write_text(text, encoding="utf-8")
    return rel
