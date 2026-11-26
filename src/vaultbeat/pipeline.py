"""The heartbeat: fetch -> dedupe -> enrich -> summarize -> write notes -> daily note -> profile -> save state."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .enrich import enrich_items
from .profile import update_current_focus
from .sources.base import Source
from .state import State
from .summarize import Summarizer, build_summarizer
from .writer import existing_archive_ids, update_daily, write_note

HEADINGS = {"x_bookmarks": "X 收藏 · 自动拉取"}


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
    tz = cfg["timezone"]
    today = today or today_in(tz)
    sources = build_sources(cfg) if sources is None else sources
    summarizer = summarizer or build_summarizer(cfg)
    do_enrich = cfg["enrich"].get("fetch_links", True) if enrich is None else enrich
    notes_cfg = cfg["notes"]
    topic_field = notes_cfg.get("topic_field", "topics")
    scan_dirs = notes_cfg.get("dedupe_scan_dirs") or []
    state = State(vault)

    report: dict = {"date": today.isoformat(), "sources": {}}
    for src in sources:
        fetched = src.fetch_new(state)
        # skip posts already in the vault, e.g. saved by hand before vaultbeat existed
        known = existing_archive_ids(vault, scan_dirs + [src.inbox_dir])
        items = [i for i in fetched if i.id not in known]
        if do_enrich and items:
            enrich_items(items, max_chars=int(cfg["enrich"].get("max_chars", 6000)))
        scfg = cfg["sources"].get(src.name, {})
        written = []
        for item in items:
            summarizer.summarize(item)
            rel = write_note(
                vault, item, src.inbox_dir, today,
                pattern=scfg.get("filename", "{captured} - {author} - {title}.md"),
                date_subdir=bool(scfg.get("date_subdir", False)),
                tz=tz, topic_field=topic_field,
            )
            written.append((rel, item))
        if written:
            d = cfg["daily"]
            update_daily(vault, d["dir"], today, src.name, HEADINGS.get(src.name, src.name), written,
                         template=d.get("template"), topic_field=topic_field)
        # mark seen only after notes are on disk, so a crash means a retry, not a loss
        state.mark_seen(src.name, [i.id for i in fetched])
        state.save()
        report["sources"][src.name] = {"fetched": len(fetched), "written": len(written),
                                       "skipped_existing": len(fetched) - len(items)}

    pcfg = cfg["profile"]
    update_current_focus(
        vault, pcfg["dir"], list(dict.fromkeys(scan_dirs + [s.inbox_dir for s in sources])), today,
        int(pcfg.get("window_days", 14)), int(pcfg.get("top_n", 15)),
        filename=pcfg.get("filename", "当前关注点.md"), topic_field=topic_field,
    )
    return report
