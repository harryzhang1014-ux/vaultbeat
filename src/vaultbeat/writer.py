"""Write items as Obsidian source notes and maintain the managed section of the daily note.

Note layout follows a "source record" convention: the original content comes first and is
never rewritten; machine-generated summary goes in its own clearly labelled section.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from .models import Item

_BAD_FILENAME = re.compile(r'[\\/:*?"<>|#^\[\]\n\r\t]+')


def _clean(s: str, limit: int) -> str:
    s = _BAD_FILENAME.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip(" .-")
    return s[:limit].rstrip(" .-")


def display_title(item: Item) -> str:
    if item.title:
        return item.title
    first = item.text.strip().splitlines()[0] if item.text.strip() else item.id
    return first[:60] + ("…" if len(first) > 60 else "")


def published_date(item: Item, tz: str) -> str:
    if not item.created_at:
        return ""
    try:
        dt = datetime.fromisoformat(item.created_at.replace("Z", "+00:00"))
        return dt.astimezone(ZoneInfo(tz)).date().isoformat()
    except ValueError:
        return item.created_at[:10]


def note_filename(item: Item, pattern: str, day: date) -> str:
    author = _clean(item.author_name or item.author or "unknown", 30) or "unknown"
    title = _clean(display_title(item), 40) or item.id
    return pattern.format(captured=day.isoformat(), author=author, handle=item.author, title=title, id=item.id)


def note_relpath(vault: Path, item: Item, inbox_dir: str, day: date, pattern: str, date_subdir: bool) -> str:
    folder = f"{inbox_dir}/{day.isoformat()}" if date_subdir else inbox_dir
    rel = f"{folder}/{note_filename(item, pattern, day)}"
    # avoid clobbering a different note that happens to have the same name
    if (Path(vault) / rel).exists() and _frontmatter_id(Path(vault) / rel) != item.id:
        rel = rel[:-3] + f" ({item.id}).md"
    return rel


def _frontmatter_id(p: Path) -> str:
    fm = read_frontmatter(p)
    return str(fm.get("archive_id", ""))


def read_frontmatter(p: Path) -> dict:
    try:
        text = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    if not text.startswith("---"):
        return {}
    try:
        return yaml.safe_load(text.split("---", 2)[1]) or {}
    except (yaml.YAMLError, IndexError):
        return {}


def render_note(item: Item, day: date, tz: str = "Asia/Shanghai", topic_field: str = "topics") -> str:
    author = f"{item.author_name} (@{item.author})" if item.author_name else f"@{item.author}"
    fm = {
        "type": "source",
        "status": "unprocessed",
        "source_kind": "x-post",
        "author": author,
        "published": published_date(item, tz),
        "captured": day.isoformat(),
        "capture_method": "vaultbeat",
        "url": item.url,
        topic_field: item.tags,
        "archive_id": item.id,
        "summarized": bool(item.summary),
    }
    out = ["---", yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip(), "---", ""]
    out.append(f"# {display_title(item)}\n")

    out.append("## 原始来源\n")
    out.append(f"- 收藏链接：{item.url}")
    out.append(f"- 作者：{author}　发布：{fm['published'] or '未知'}")
    out.append(f"- 收录：{day.isoformat()}（vaultbeat 自动拉取）\n")

    out.append("## 原文\n")
    out.append(item.text.strip() + "\n")
    if item.quoted_text:
        out.append("## 引用内容\n")
        out += ["> " + line for line in item.quoted_text.strip().splitlines()]
        out.append("")
    if item.links:
        out.append("## 链接\n")
        for link in item.links:
            line = f"- [{link.title or link.url}]({link.url})"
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
    if item.summary:
        out.append("## 自动摘要（机器生成，未核实）\n")
        out.append(item.summary + "\n")
        if item.key_points:
            out += [f"- {p}" for p in item.key_points]
            out.append("")
    return "\n".join(out).rstrip() + "\n"


def write_note(vault: Path, item: Item, inbox_dir: str, day: date, pattern: str = "{captured} - {author} - {title}.md",
               date_subdir: bool = False, tz: str = "Asia/Shanghai", topic_field: str = "topics") -> str:
    rel = note_relpath(vault, item, inbox_dir, day, pattern, date_subdir)
    p = Path(vault) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(render_note(item, day, tz, topic_field), encoding="utf-8")
    return rel


def existing_archive_ids(vault: Path, scan_dirs: list[str]) -> set[str]:
    """IDs of posts already in the vault (including ones saved by hand), to avoid duplicates."""
    ids: set[str] = set()
    for d in scan_dirs:
        base = Path(vault) / d
        if not base.exists():
            continue
        for p in base.rglob("*.md"):
            aid = read_frontmatter(p).get("archive_id")
            if aid:
                ids.add(str(aid))
    return ids


def _markers(source: str) -> tuple[str, str]:
    return f"<!-- vaultbeat:{source}:start -->", f"<!-- vaultbeat:{source}:end -->"


def _new_daily(vault: Path, template: str | None, day: date) -> str:
    if template:
        t = Path(vault) / (template if template.endswith(".md") else template + ".md")
        if t.exists():
            text = t.read_text(encoding="utf-8")
            text = re.sub(r"\{\{date(?::[^}]*)?\}\}", day.isoformat(), text)
            return text.replace("{{title}}", day.isoformat())
    return f"# {day.isoformat()}\n"


def update_daily(vault: Path, daily_dir: str, day: date, source: str, heading: str, entries: list[tuple[str, Item]],
                 template: str | None = None, topic_field: str = "topics") -> str:
    """Replace (or append) this source's managed block in the daily note. Hand-written text is untouched."""
    rel = f"{daily_dir}/{day.isoformat()}.md"
    p = Path(vault) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    start, end = _markers(source)
    existing = p.read_text(encoding="utf-8") if p.exists() else _new_daily(vault, template, day)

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
            shown = item.tags[:4]
            line += " " + (" ".join(f"#{t}" for t in shown) if topic_field == "tags" else f"（{'、'.join(shown)}）")
        new_lines.append(line)
    lines = list(dict.fromkeys(new_lines + old_lines))

    block = f"{start}\n## {heading}（{len(lines)}）\n\n" + "\n".join(lines) + f"\n{end}"
    if start in existing and end in existing:
        before, rest = existing.split(start, 1)
        text = before + block + rest.split(end, 1)[1]
    else:
        text = existing.rstrip() + "\n\n" + block + "\n"
    p.write_text(text, encoding="utf-8")
    return rel
