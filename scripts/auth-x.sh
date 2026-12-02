#!/bin/sh
# One-time X OAuth: asks for the Client ID, writes the refresh token outside any repo.
set -e
cd "$(dirname "$0")/.."
mkdir -p "$HOME/.config/vaultbeat"
printf 'Paste X OAuth 2.0 Client ID, then Enter: '
read -r X_CLIENT_ID
export X_CLIENT_ID
./.venv/bin/vaultbeat auth x --out "$HOME/.config/vaultbeat/x_refresh.token"
