"""X (Twitter) bookmarks via the official API v2 with OAuth 2.0 user context.

Scopes needed: tweet.read users.read bookmark.read offline.access
Run `vaultbeat auth x` once locally to obtain a refresh token.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx

from ..models import Item, Link
from ..state import State

API = "https://api.x.com/2"
TOKEN_URL = f"{API}/oauth2/token"
SCOPES = ["tweet.read", "users.read", "bookmark.read", "offline.access"]

BOOKMARK_PARAMS = {
    "max_results": "100",
    "tweet.fields": "created_at,author_id,entities,note_tweet,referenced_tweets,attachments",
    "expansions": "author_id,referenced_tweets.id,attachments.media_keys",
    "user.fields": "username,name",
    "media.fields": "type,url,preview_image_url",
}


class XAuthError(RuntimeError):
    pass


def refresh_access_token(
    client: httpx.Client, client_id: str, refresh_token: str, client_secret: str | None = None
) -> tuple[str, str]:
    """Exchange a refresh token for (access_token, new_refresh_token)."""
    data = {"grant_type": "refresh_token", "refresh_token": refresh_token, "client_id": client_id}
    auth = (client_id, client_secret) if client_secret else None
    r = client.post(TOKEN_URL, data=data, auth=auth)
    if r.status_code != 200:
        raise XAuthError(f"token refresh failed ({r.status_code}): {r.text[:300]}")
    body = r.json()
    return body["access_token"], body.get("refresh_token", refresh_token)


def persist_rotated_refresh_token(new_token: str, old_token: str) -> None:
    """X may rotate refresh tokens. Write the new one where the caller asked; never print it."""
    if new_token == old_token:
        return
    out = os.environ.get("X_REFRESH_TOKEN_OUT")
    if out:
        p = Path(out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(new_token, encoding="utf-8")
        os.chmod(p, 0o600)
    else:
        print(
            "warning: X issued a new refresh token but X_REFRESH_TOKEN_OUT is not set; "
            "the next run may fail to authenticate.",
            file=sys.stderr,
        )


def _expand_text(text: str, entities: dict | None) -> str:
    for u in (entities or {}).get("urls", []) or []:
        short, full = u.get("url"), u.get("expanded_url") or u.get("unwound_url")
        if short and full:
            text = text.replace(short, full)
    return text


def _links(entities: dict | None) -> list[Link]:
    out: list[Link] = []
    for u in (entities or {}).get("urls", []) or []:
        full = u.get("unwound_url") or u.get("expanded_url")
        if not full:
            continue
        # skip links that just point back at media / the post itself
        if "/photo/" in full or "/video/" in full:
            continue
        out.append(Link(url=full, title=u.get("title", "") or "", description=u.get("description", "") or ""))
    return out


def parse_bookmarks_page(payload: dict) -> list[Item]:
    """Pure function: one /bookmarks response -> Items. Kept separate for testing."""
    inc = payload.get("includes", {}) or {}
    users = {u["id"]: u for u in inc.get("users", []) or []}
    tweets = {t["id"]: t for t in inc.get("tweets", []) or []}
    media = {m["media_key"]: m for m in inc.get("media", []) or []}

    items: list[Item] = []
    for t in payload.get("data", []) or []:
        note = t.get("note_tweet") or {}
        raw_text = note.get("text") or t.get("text", "")
        entities = note.get("entities") or t.get("entities")
        user = users.get(t.get("author_id", ""), {})
        handle = user.get("username", "")

        quoted = ""
        for ref in t.get("referenced_tweets", []) or []:
            rt = tweets.get(ref.get("id", ""))
            if rt and ref.get("type") in ("quoted", "replied_to"):
                rnote = rt.get("note_tweet") or {}
                quoted = _expand_text(rnote.get("text") or rt.get("text", ""), rnote.get("entities") or rt.get("entities"))
                break

        media_urls = []
        for key in (t.get("attachments", {}) or {}).get("media_keys", []) or []:
            m = media.get(key, {})
            u = m.get("url") or m.get("preview_image_url")
            if u:
                media_urls.append(u)

        items.append(
            Item(
                source="x_bookmarks",
                id=t["id"],
                url=f"https://x.com/{handle or 'i'}/status/{t['id']}",
                author=handle,
                author_name=user.get("name", ""),
                created_at=t.get("created_at", ""),
                text=_expand_text(raw_text, entities),
                links=_links(entities),
                media=media_urls,
                quoted_text=quoted,
            )
        )
    return items


class XBookmarksSource:
    name = "x_bookmarks"

    def __init__(self, cfg: dict, client: httpx.Client | None = None):
        self.cfg = cfg
        self.inbox_dir = cfg.get("inbox_dir", "Inbox/X")
        self.client = client or httpx.Client(timeout=30)

    def _auth(self) -> str:
        cid = os.environ.get("X_CLIENT_ID")
        rt = os.environ.get("X_REFRESH_TOKEN")
        if not cid or not rt:
            raise XAuthError("X_CLIENT_ID and X_REFRESH_TOKEN must be set (run `vaultbeat auth x` first)")
        access, new_rt = refresh_access_token(self.client, cid, rt, os.environ.get("X_CLIENT_SECRET") or None)
        persist_rotated_refresh_token(new_rt, rt)
        return access

    def _get(self, path: str, token: str, params: dict | None = None) -> dict:
        r = self.client.get(f"{API}{path}", headers={"Authorization": f"Bearer {token}"}, params=params)
        if r.status_code == 429:
            raise RuntimeError("X API rate limit hit; try again later")
        r.raise_for_status()
        return r.json()

    def fetch_new(self, state: State) -> list[Item]:
        token = self._auth()
        me = self._get("/users/me", token)["data"]["id"]
        seen = state.seen(self.name)
        first_run = state.is_first_run(self.name)
        limit = int(self.cfg.get("first_run_limit", 100)) if first_run else None
        max_pages = int(self.cfg.get("max_pages", 5))

        out: list[Item] = []
        params = dict(BOOKMARK_PARAMS)
        for _ in range(max_pages):
            page = self._get(f"/users/{me}/bookmarks", token, params)
            for item in parse_bookmarks_page(page):
                # Bookmarks come newest-first; the first already-seen id means we're caught up.
                if item.id in seen:
                    return out
                out.append(item)
                if limit is not None and len(out) >= limit:
                    return out
            nxt = (page.get("meta") or {}).get("next_token")
            if not nxt:
                break
            params["pagination_token"] = nxt
        return out
