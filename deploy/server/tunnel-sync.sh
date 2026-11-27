#!/bin/bash
## =============================================================================
## deploy/server/tunnel-sync.sh — keep the agent in step with the tunnel address
## =============================================================================
## A Cloudflare quick tunnel gets a NEW random address every time cloudflared
## (re)starts. The agent only accepts logins and messages from its own public
## address (TE_PUBLIC_ORIGIN, Origin check), so after a restart it must learn
## the new one. This script, run every minute from the deploy user's crontab:
##   1. reads the latest trycloudflare.com address from cloudflared's log;
##   2. if it differs from tunnel.env, rewrites tunnel.env, writes the address
##      to CURRENT_URL (send that link to the researcher) and recreates ONLY
##      the agent container so it picks the new value up.
## Crontab line (deploy user):
##   * * * * * /home/deploy/token-economy-verifier/deploy/server/tunnel-sync.sh >> /home/deploy/token-economy-verifier/tunnel-sync.log 2>&1
## =============================================================================
set -euo pipefail
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

DIR="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$DIR"
exec 9>"$DIR/.tunnel-sync.lock"
flock -n 9 || exit 0   # a previous run is still busy

P=(docker compose -p te-verifier -f compose.yml -f deploy/server/compose.server.yml)
cid=$("${P[@]}" ps -q cloudflared 2>/dev/null || true)
[ -n "$cid" ] || exit 0

# Only the address in cloudflared's banner box ("INF |  https://<words>.trycloudflare.com  |").
# Other trycloudflare.com hosts appear in error lines (api.) and in the email
# PIN flow (login.) and must never become the agent's origin.
url=$(docker logs "$cid" 2>&1 \
  | grep -E '^\S+ INF \|\s+https://[a-z0-9-]+\.trycloudflare\.com\s+\|' \
  | grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' \
  | grep -vE '^https://(api|login|www)\.' | tail -1 || true)
[ -n "$url" ] || exit 0

current=$(sed -n 's/^TE_PUBLIC_ORIGIN=//p' tunnel.env 2>/dev/null || true)
if [ "$url" != "$current" ]; then
  umask 077
  printf 'TE_PUBLIC_ORIGIN=%s\n' "$url" > tunnel.env.new
  mv tunnel.env.new tunnel.env
  printf '%s/chat\n' "$url" > CURRENT_URL
  "${P[@]}" up -d --no-deps agent
  echo "$(date -Is) tunnel address is now $url (agent recreated)"
fi
