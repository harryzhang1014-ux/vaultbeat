from datetime import date

from vaultbeat.cli import main as cli_main
from vaultbeat.config import load_config
from vaultbeat.enrich import extract
from vaultbeat.models import Item, Link
from vaultbeat.pipeline import run
from vaultbeat.state import State
from vaultbeat.writer import read_frontmatter


class FakeSource:
    name = "x_bookmarks"
    inbox_dir = "Sources/X"

    def __init__(self, batches):
        self.batches = list(batches)

    def fetch_new(self, state):
        batch = self.batches.pop(0)
        seen = state.seen(self.name)
        return [i for i in batch if i.id not in seen]


class TopicSummarizer:
    def summarize(self, item):
        item.title = f"标题{item.id}"
        item.summary = "一句话摘要"
        item.key_points = ["要点一"]
        item.tags = ["AI", "一人公司"]


def _item(i, text="hello"):
    return Item(source="x_bookmarks", id=i, url=f"https://x.com/a/status/{i}", author="a", author_name="Alice",
                created_at="2026-11-22T20:00:00.000Z", text=text, links=[Link(url="https://example.com", title="Ex")])


def _cfg(tmp_path, **extra):
    cfg = load_config(None, vault_path=str(tmp_path))
    cfg["daily"] = {"dir": "Daily", "template": "Templates/日记"}
    cfg["profile"]["dir"] = "Self"
    cfg["notes"]["dedupe_scan_dirs"] = ["Sources"]
    cfg.update(extra)
    return cfg


def test_run_writes_source_notes_daily_profile_and_state(tmp_path):
    cfg = _cfg(tmp_path)
    day = date(2026, 11, 23)
    (tmp_path / "Templates").mkdir()
    (tmp_path / "Templates/日记.md").write_text('---\ncreated: "{{date:YYYY-MM-DD}}"\n---\n\n# {{date:YYYY-MM-DD}}\n\n## 捕捉\n\n- \n', encoding="utf-8")
    # a post the user saved by hand earlier must not be duplicated
    (tmp_path / "Sources/Inbox").mkdir(parents=True)
    (tmp_path / "Sources/Inbox/manual.md").write_text("---\nsource_kind: x-post\narchive_id: '1'\ncaptured: 2026-11-20\ntags: [AI]\n---\n# 手动保存\n", encoding="utf-8")

    src = FakeSource([[_item("2"), _item("1")], [_item("3"), _item("2")]])
    r1 = run(cfg, sources=[src], summarizer=TopicSummarizer(), today=day, enrich=False)
    assert r1["sources"]["x_bookmarks"] == {"fetched": 2, "written": 1, "skipped_existing": 1}

    note_path = tmp_path / "Sources/X/2026-11-23 - Alice - 标题2.md"
    fm = read_frontmatter(note_path)
    assert fm["type"] == "source" and fm["status"] == "unprocessed" and fm["source_kind"] == "x-post"
    assert fm["author"] == "Alice (@a)" and fm["archive_id"] == "2" and fm["topics"] == ["AI", "一人公司"]
    assert fm["published"] == "2026-11-23"  # 20:00 UTC on the 22nd is the 23rd in Shanghai
    body = note_path.read_text(encoding="utf-8")
    assert body.index("## 原文") < body.index("## 自动摘要（机器生成，未核实）")

    r2 = run(cfg, sources=[src], summarizer=TopicSummarizer(), today=day, enrich=False)
    assert r2["sources"]["x_bookmarks"]["written"] == 1
    daily = (tmp_path / "Daily/2026-11-23.md").read_text(encoding="utf-8")
    assert daily.startswith('---\ncreated: "2026-11-23"') and "# 2026-11-23" in daily  # built from template
    assert daily.count("<!-- vaultbeat:x_bookmarks:start -->") == 1
    assert "（2）" in daily and "[[Sources/X/2026-11-23 - Alice - 标题3|标题3]]" in daily
    assert "#AI" not in daily and "（AI、一人公司）" in daily

    focus = (tmp_path / "Self/当前关注点.md").read_text(encoding="utf-8")
    assert focus.startswith("---\ntype: system")
    assert "- AI ×3" in focus and "基于 3 条" in focus  # includes the hand-saved post via its tags
    assert State(tmp_path).seen("x_bookmarks") == {"1", "2", "3"}


def test_hand_written_daily_text_is_kept(tmp_path):
    cfg = _cfg(tmp_path)
    daily = tmp_path / "Daily/2026-11-23.md"
    daily.parent.mkdir(parents=True)
    daily.write_text("# 2026-11-23\n\n我手写的内容\n", encoding="utf-8")
    run(cfg, sources=[FakeSource([[_item("5")]])], summarizer=TopicSummarizer(), today=date(2026, 11, 23), enrich=False)
    text = daily.read_text(encoding="utf-8")
    assert text.startswith("# 2026-11-23\n\n我手写的内容") and "vaultbeat:x_bookmarks:start" in text


def test_null_summarizer_still_writes(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    cfg = _cfg(tmp_path)
    run(cfg, sources=[FakeSource([[_item("9", "first line: of a post?\nsecond")]])], today=date(2026, 11, 23), enrich=False)
    p = tmp_path / "Sources/X/2026-11-23 - Alice - first line of a post.md"
    text = p.read_text(encoding="utf-8")
    assert "# first line: of a post?" in text and "summarized: false" in text and "自动摘要" not in text


def test_extract_html():
    html = "<html><head><title>T</title><meta name='description' content='D'><script>x()</script></head><body><nav>menu</nav><p>Body  text</p></body></html>"
    assert extract(html, 100) == ("T", "D", "Body text")


def test_init_vault_does_not_overwrite(tmp_path):
    (tmp_path / "AGENTS.md").write_text("mine", encoding="utf-8")
    cli_main(["init-vault", str(tmp_path)])
    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == "mine"
    assert (tmp_path / "About-Me/identity.md").exists()
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8").strip() == "@AGENTS.md"
