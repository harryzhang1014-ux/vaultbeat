"""One-time local OAuth 2.0 (PKCE) flow to obtain an X refresh token.

Usage:  X_CLIENT_ID=... vaultbeat auth x --out x_refresh.token
Register http://127.0.0.1:8765/callback as a callback URL in your X app settings.
"""
from __future__ import annotations

import base64
import hashlib
import http.server
import os
import secrets
import threading
import urllib.parse
import webbrowser
from pathlib import Path

import httpx

from .sources.x_bookmarks import SCOPES, TOKEN_URL

AUTHORIZE_URL = "https://x.com/i/oauth2/authorize"


def _pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:128]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def build_authorize_url(client_id: str, redirect_uri: str, state: str, challenge: str) -> str:
    q = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": " ".join(SCOPES),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return f"{AUTHORIZE_URL}?{urllib.parse.urlencode(q, quote_via=urllib.parse.quote)}"


def run_auth_flow(out_path: str, port: int = 8765) -> None:
    client_id = os.environ.get("X_CLIENT_ID")
    if not client_id:
        raise SystemExit("set X_CLIENT_ID first")
    client_secret = os.environ.get("X_CLIENT_SECRET") or None
    redirect_uri = f"http://127.0.0.1:{port}/callback"
    verifier, challenge = _pkce()
    state = secrets.token_urlsafe(16)
    result: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if qs.get("state", [""])[0] != state:
                result["error"] = "state mismatch"
            elif "code" in qs:
                result["code"] = qs["code"][0]
            else:
                result["error"] = qs.get("error", ["unknown"])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("vaultbeat: you can close this tab.".encode())

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", port), Handler)
    t = threading.Thread(target=server.handle_request, daemon=True)
    t.start()
    url = build_authorize_url(client_id, redirect_uri, state, challenge)
    print("Open this URL to authorize (opening your browser):\n" + url)
    webbrowser.open(url)
    t.join(timeout=300)
    server.server_close()
    if "code" not in result:
        raise SystemExit(f"authorization failed: {result.get('error', 'timed out')}")

    data = {
        "grant_type": "authorization_code",
        "code": result["code"],
        "redirect_uri": redirect_uri,
        "code_verifier": verifier,
        "client_id": client_id,
    }
    auth = (client_id, client_secret) if client_secret else None
    r = httpx.post(TOKEN_URL, data=data, auth=auth, timeout=30)
    if r.status_code != 200:
        raise SystemExit(f"token exchange failed ({r.status_code}): {r.text[:300]}")
    refresh = r.json().get("refresh_token")
    if not refresh:
        raise SystemExit("no refresh_token returned; is the offline.access scope enabled?")
    p = Path(out_path)
    p.write_text(refresh, encoding="utf-8")
    os.chmod(p, 0o600)
    print(f"Refresh token written to {p} (keep it secret; store it as the X_REFRESH_TOKEN secret).")
