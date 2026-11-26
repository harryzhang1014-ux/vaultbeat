"""Configuration: YAML file merged over defaults. Secrets come from env vars only."""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

DEFAULTS: dict[str, Any] = {
    "vault_path": "./vault",
    "timezone": "Asia/Shanghai",
    "sources": {
        "x_bookmarks": {
            "enabled": True,
            "inbox_dir": "Inbox/X",
            # placeholders: {captured} {author} {handle} {title} {id}
            "filename": "{captured} - {author} - {title}.md",
            "date_subdir": False,
            "max_pages": 5,
            "first_run_limit": 100,
        }
    },
    "notes": {
        "topic_field": "topics",        # frontmatter key for LLM topics; "tags" makes them Obsidian tags
        "dedupe_scan_dirs": [],         # extra folders whose notes' archive_id count as already saved
    },
    "enrich": {"fetch_links": True, "max_chars": 6000},
    "summarize": {
        "enabled": True,
        "model": "claude-opus-5-5",
        "effort": "medium",
        "language": "zh",
    },
    "daily": {"dir": "Daily", "template": None},
    "profile": {"dir": "About-Me", "filename": "当前关注点.md", "window_days": 14, "top_n": 15},
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: str | Path | None = None, **overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {}
    if path:
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"config file not found: {p}")
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    cfg = _merge(DEFAULTS, data)
    for k, v in overrides.items():
        if v is not None:
            cfg[k] = v
    cfg["vault_path"] = str(Path(cfg["vault_path"]).expanduser())
    return cfg
