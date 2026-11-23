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
            "max_pages": 5,
            "first_run_limit": 100,
        }
    },
    "enrich": {"fetch_links": True, "max_chars": 6000},
    "summarize": {
        "enabled": True,
        "model": "claude-opus-5-5",
        "effort": "medium",
        "language": "zh",
    },
    "daily": {"dir": "Daily"},
    "profile": {"dir": "About-Me", "window_days": 14, "top_tags": 15},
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
