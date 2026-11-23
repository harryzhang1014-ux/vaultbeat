"""The heartbeat: fetch -> enrich -> summarize -> write notes -> daily note -> profile -> save state."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .enrich import enrich_items
from .profile import update_current_focus
from .sources.base import Source
from .state import State
from .summarize import Summarizer, build_summarizer
from .writer import update_daily, write_note

HEADINGS = {"x_bookmarks": "X 收藏"}


def build_sources(cfg: dict) -> list[Source]:
    sources: list[Source] = []
    xcfg = cfg["sources"].get("x_bookmarks", {})
    if xcfg.get("enabled"):
        from .sources.x_bookmarks import XBookmarksSource

        sources.append(XBookmarksSource(xcfg))
    return sources


def today_in(tz: str) -> date:
    return datetime.now(ZoneInfo(tz)).date()


def run(
    cfg: dict,
    sources: list[Source] | None = None,
    summarizer: Summarizer | None = None,
    today: date | None = None,
    enrich: bool | None = None,
) -> dict:
    vault = Path(cfg["vault_path"])
    vault.mkdir(parents=True, exist_ok=True)
    today = today or today_in(cfg["timezone"])
    sources = build_sources(cfg) if sources is None else sources
    summarizer = summarizer or build_summarizer(cfg)
    do_enrich = cfg["enrich"].get("fetch_links", True) if enrich is None else enrich
    state = State(vault)

    report: dict = {"date": today.isoformat(), "sources": {}}
    for src in sources:
        items = src.fetch_new(state)
        if do_enrich and items:
            enrich_items(items, max_chars=int(cfg["enrich"].get("max_chars", 6000)))
        written = []
        for item in items:
            summarizer.summarize(item)
            written.append((write_note(vault, item, src.inbox_dir, today), item))
        if written:
            update_daily(vault, cfg["daily"]["dir"], today, src.name, HEADINGS.get(src.name, src.name), written)
        # mark seen only after notes are on disk, so a crash means a retry, not a loss
        state.mark_seen(src.name, [i.id for i in items])
        state.save()
        report["sources"][src.name] = len(items)

    pcfg = cfg["profile"]
    update_current_focus(
        vault,
        pcfg["dir"],
        [s.inbox_dir for s in sources],
        today,
        int(pcfg.get("window_days", 14)),
        int(pcfg.get("top_tags", 15)),
    )
    return report
