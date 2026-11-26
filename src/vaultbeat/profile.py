"""Maintain a "current focus" note from recently captured posts, so agents know what the user is into right now.

Counts every source note with `source_kind: x-post` whose `captured` date falls in the window,
including posts saved by hand, using the configured topic field (falls back to `tags`).
Hand-written profile notes are never touched.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from .writer import read_frontmatter

HEADER = "<!-- 由 vaultbeat 自动生成，每次心跳覆盖；请勿手改。 -->\n"


def _title(p: Path) -> str:
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return p.stem


def _as_date(v) -> date | None:
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def recent_notes(vault: Path, scan_dirs: list[str], today: date, window_days: int) -> list[tuple[date, Path, dict]]:
    cutoff = today - timedelta(days=window_days - 1)
    found = []
    visited: set[Path] = set()  # scan dirs may overlap (e.g. "Sources" and "Sources/X")
    for d in scan_dirs:
        base = Path(vault) / d
        if not base.exists():
            continue
        for p in base.rglob("*.md"):
            if p.resolve() in visited:
                continue
            visited.add(p.resolve())
            fm = read_frontmatter(p)
            if fm.get("source_kind") != "x-post":
                continue
            day = _as_date(fm.get("captured"))
            if day and cutoff <= day <= today:
                found.append((day, p, fm))
    return sorted(found, key=lambda x: (x[0], x[1].name), reverse=True)


def update_current_focus(vault: Path, profile_dir: str, scan_dirs: list[str], today: date, window_days: int = 14,
                         top_n: int = 15, filename: str = "当前关注点.md", topic_field: str = "topics") -> str:
    vault = Path(vault)
    notes = recent_notes(vault, scan_dirs, today, window_days)
    topics: Counter[str] = Counter()
    authors: Counter[str] = Counter()
    for _, _, fm in notes:
        topics.update(str(t) for t in (fm.get(topic_field) or fm.get("tags") or []))
        if fm.get("author"):
            authors[str(fm["author"])] += 1

    out = [
        "---",
        "type: system",
        "status: active",
        f"updated: {today.isoformat()}",
        "---",
        HEADER,
        f"# 当前关注点（最近 {window_days} 天）\n",
        f"基于 {len(notes)} 条 X 收藏自动统计，只反映收藏行为，不代表结论或立场。\n",
        "## 高频主题\n",
    ]
    out += [f"- {t} ×{n}" for t, n in topics.most_common(top_n)] or ["- （暂无主题，可能未开启自动摘要）"]
    out.append("\n## 常收藏的作者\n")
    out += [f"- {a} ×{n}" for a, n in authors.most_common(10)] or ["- （暂无）"]
    out.append("\n## 最近收藏\n")
    for day, p, _ in notes[:20]:
        rel = p.relative_to(vault).as_posix()[:-3]
        out.append(f"- {day.isoformat()} [[{rel}|{_title(p)}]]")
    rel = f"{profile_dir}/{filename}"
    target = vault / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
    return rel
