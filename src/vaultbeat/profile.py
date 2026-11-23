"""Maintain About-Me/current-focus.md from recent notes, so agents know what the user is into right now.

identity.md (hand-written) and preferences.md (agent-maintained, with evidence) are never touched here.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import yaml

HEADER = (
    "<!-- 由 vaultbeat 自动生成，每次心跳覆盖；请勿手改。稳定信息写在 identity.md。 -->\n"
)


def _frontmatter(p: Path) -> dict:
    text = p.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    try:
        return yaml.safe_load(text.split("---", 2)[1]) or {}
    except yaml.YAMLError:
        return {}


def _title(p: Path) -> str:
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return p.stem


def recent_notes(vault: Path, inbox_dirs: list[str], today: date, window_days: int) -> list[tuple[date, Path]]:
    cutoff = today - timedelta(days=window_days - 1)
    found = []
    for d in inbox_dirs:
        base = Path(vault) / d
        if not base.exists():
            continue
        for day_dir in base.iterdir():
            try:
                day = date.fromisoformat(day_dir.name)
            except ValueError:
                continue
            if cutoff <= day <= today and day_dir.is_dir():
                found += [(day, p) for p in day_dir.glob("*.md")]
    return sorted(found, key=lambda x: (x[0], x[1].name), reverse=True)


def update_current_focus(vault: Path, profile_dir: str, inbox_dirs: list[str], today: date, window_days: int = 14, top_tags: int = 15) -> str:
    notes = recent_notes(vault, inbox_dirs, today, window_days)
    tags: Counter[str] = Counter()
    authors: Counter[str] = Counter()
    for _, p in notes:
        fm = _frontmatter(p)
        tags.update(fm.get("tags") or [])
        if fm.get("author"):
            authors[fm["author"]] += 1

    out = [HEADER, f"# 当前关注点（最近 {window_days} 天）\n", f"更新于 {today.isoformat()}，基于 {len(notes)} 条收藏。\n"]
    out.append("## 高频主题\n")
    out += [f"- #{t} ×{n}" for t, n in tags.most_common(top_tags)] or ["- （暂无标签，可能未开启总结）"]
    out.append("\n## 常收藏的作者\n")
    out += [f"- {a} ×{n}" for a, n in authors.most_common(10)] or ["- （暂无）"]
    out.append("\n## 最近收藏\n")
    for day, p in notes[:20]:
        rel = p.relative_to(vault).as_posix()[:-3]
        out.append(f"- {day.isoformat()} [[{rel}|{_title(p)}]]")
    rel = f"{profile_dir}/current-focus.md"
    target = Path(vault) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
    return rel
