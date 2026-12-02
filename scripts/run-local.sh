#!/bin/sh
# Run one heartbeat locally against a vault, using credentials kept in ~/.config/vaultbeat.
# Usage: sh scripts/run-local.sh /path/to/vault
set -e
cd "$(dirname "$0")/.."
VAULT="$1"
CONF="$HOME/.config/vaultbeat"
if [ ! -s "$CONF/x_client_id" ]; then
  printf 'Paste X OAuth 2.0 Client ID, then Enter: '
  read -r cid
  printf '%s' "$cid" > "$CONF/x_client_id"
fi
X_CLIENT_ID="$(cat "$CONF/x_client_id")"
X_REFRESH_TOKEN="$(cat "$CONF/x_refresh.token")"
X_REFRESH_TOKEN_OUT="$CONF/x_refresh.token"
export X_CLIENT_ID X_REFRESH_TOKEN X_REFRESH_TOKEN_OUT
./.venv/bin/vaultbeat run --vault "$VAULT" --config "$VAULT/vaultbeat.yaml"
echo "vaultbeat: done"
