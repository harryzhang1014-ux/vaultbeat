import json
from pathlib import Path

import httpx

from vaultbeat.sources.x_bookmarks import XBookmarksSource, parse_bookmarks_page
from vaultbeat.state import State

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "bookmarks_page.json").read_text())


def test_parse_uses_long_text_expands_links_and_quotes():
    items = parse_bookmarks_page(FIXTURE)
    assert [i.id for i in items] == ["1900000000000000002", "1900000000000000001"]
    a = items[0]
    assert a.text.startswith("A long post about agent memory")
    assert "https://example.com/agent-memory" in a.text and "t.co" not in a.text
    assert a.author == "alice_ai" and a.url == "https://x.com/alice_ai/status/1900000000000000002"
    assert a.links[0].title == "Agent Memory"
    assert a.quoted_text == "The original quoted thought."
    assert a.media == ["https://pbs.twimg.com/media/x.jpg"]
    # photo self-links are not treated as articles
    assert items[1].links == []


def _mock_client(pages):
    calls = {"bookmarks": 0, "token_posts": []}

    def handler(request: httpx.Request):
        if request.url.path.endswith("/oauth2/token"):
            calls["token_posts"].append(request.content.decode())
            return httpx.Response(200, json={"access_token": "AT", "refresh_token": "RT2"})
        if request.url.path.endswith("/users/me"):
            return httpx.Response(200, json={"data": {"id": "99"}})
        if "/bookmarks" in request.url.path:
            page = pages[calls["bookmarks"]]
            calls["bookmarks"] += 1
            return httpx.Response(200, json=page)
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def test_fetch_stops_at_seen_and_persists_rotated_token(tmp_path, monkeypatch):
    out = tmp_path / "rt"
    monkeypatch.setenv("X_CLIENT_ID", "cid")
    monkeypatch.setenv("X_REFRESH_TOKEN", "RT1")
    monkeypatch.setenv("X_REFRESH_TOKEN_OUT", str(out))
    page = dict(FIXTURE, meta={"next_token": "n2"})
    client, calls = _mock_client([page, FIXTURE])

    state = State(tmp_path)
    state.mark_seen("x_bookmarks", ["1900000000000000001"])
    items = XBookmarksSource({"max_pages": 5}, client=client).fetch_new(state)

    assert [i.id for i in items] == ["1900000000000000002"]
    assert calls["bookmarks"] == 1  # stopped as soon as it hit a seen id
    assert out.read_text() == "RT2"
    assert "grant_type=refresh_token" in calls["token_posts"][0]


def test_first_run_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("X_CLIENT_ID", "cid")
    monkeypatch.setenv("X_REFRESH_TOKEN", "RT1")
    monkeypatch.delenv("X_REFRESH_TOKEN_OUT", raising=False)
    client, _ = _mock_client([FIXTURE])
    items = XBookmarksSource({"first_run_limit": 1}, client=client).fetch_new(State(tmp_path))
    assert len(items) == 1
