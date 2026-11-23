from datetime import date

from vaultbeat.cli import main as cli_main
from vaultbeat.config import load_config
from vaultbeat.enrich import extract
from vaultbeat.models import Item, Link
from vaultbeat.pipeline import run
from vaultbeat.state import State


class FakeSource:
    name = "x_bookmarks"
    inbox_dir = "Inbox/X"

    def __init__(self, batches):
        self.batches = list(batches)

    def fetch_new(self, state):
        batch = self.batches.pop(0)
        seen = state.seen(self.name)
        return [i for i in batch if i.id not in seen]


class TagSummarizer:
    def summarize(self, item):
        item.title = f"Title {item.id}"
        item.summary = "一句话摘要"
        item.key_points = ["要点一"]
        item.tags = ["ai-agents", "obsidian"]


def _item(i, text="hello"):
    return Item(source="x_bookmarks", id=i, url=f"https://x.com/a/status/{i}", author="a", text=text,
                links=[Link(url="https://example.com", title="Ex")])


def test_run_writes_notes_daily_profile_and_state(tmp_path):
    cfg = load_config(None, vault_path=str(tmp_path))
    day = date(2026, 11, 23)
    daily = tmp_path / "Daily" / "2026-11-23.md"
    daily.parent.mkdir(parents=True)
    daily.write_text("# 2026-11-23\n\n我手写的内容\n", encoding="utf-8")

    src = FakeSource([[_item("2"), _item("1")], [_item("3"), _item("2")]])
    r1 = run(cfg, sources=[src], summarizer=TagSummarizer(), today=day, enrich=False)
    assert r1["sources"]["x_bookmarks"] == 2

    note = (tmp_path / "Inbox/X/2026-11-23/a-2.md").read_text(encoding="utf-8")
    assert note.startswith("---\nsource: x_bookmarks")
    assert "# Title 2" in note and "> 一句话摘要" in note and "- ai-agents" in note

    # second heartbeat same day: only the new item, daily block accumulates, hand-written text kept
    r2 = run(cfg, sources=[src], summarizer=TagSummarizer(), today=day, enrich=False)
    assert r2["sources"]["x_bookmarks"] == 1
    text = daily.read_text(encoding="utf-8")
    assert "我手写的内容" in text
    assert text.count("<!-- vaultbeat:x_bookmarks:start -->") == 1
    assert "X 收藏（3）" in text and "[[Inbox/X/2026-11-23/a-3|Title 3]]" in text

    focus = (tmp_path / "About-Me/current-focus.md").read_text(encoding="utf-8")
    assert "#ai-agents ×3" in focus and "基于 3 条收藏" in focus
    assert State(tmp_path).seen("x_bookmarks") == {"1", "2", "3"}


def test_null_summarizer_still_writes(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    cfg = load_config(None, vault_path=str(tmp_path))
    run(cfg, sources=[FakeSource([[_item("9", "first line of a post\nsecond")]])], today=date(2026, 11, 23), enrich=False)
    note = (tmp_path / "Inbox/X/2026-11-23/a-9.md").read_text(encoding="utf-8")
    assert "# first line of a post" in note and "summarized: false" in note


def test_extract_html():
    html = "<html><head><title>T</title><meta name='description' content='D'><script>x()</script></head><body><nav>menu</nav><p>Body  text</p></body></html>"
    assert extract(html, 100) == ("T", "D", "Body text")


def test_init_vault_does_not_overwrite(tmp_path, capsys):
    (tmp_path / "AGENTS.md").write_text("mine", encoding="utf-8")
    cli_main(["init-vault", str(tmp_path)])
    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == "mine"
    assert (tmp_path / "About-Me/identity.md").exists()
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8").strip() == "@AGENTS.md"
