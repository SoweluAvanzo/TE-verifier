#!/bin/bash
## =============================================================================
## deploy/server/backup.sh — nightly database backup on the shared server
## =============================================================================
## Dumps the database (custom format, as te_migrator, from inside the postgres
## container) to ~/te-backups/te-<stamp>.dump and keeps the newest 7 (disk is
## shared). Copy one off the server now and then, e.g. from the laptop:
##   scp deploy@SERVER:te-backups/$(ssh deploy@SERVER ls -t te-backups | head -1) .
## Crontab line (deploy user):
##   15 2 * * * /home/deploy/token-economy-verifier/deploy/server/backup.sh >> /home/deploy/token-economy-verifier/backup.log 2>&1
## Restore: see the RUNBOOK (pg_restore -L without the "SCHEMA - te" entry).
## =============================================================================
set -euo pipefail
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
DIR="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$HOME/te-backups"
mkdir -p "$OUT" && chmod 700 "$OUT"
cd "$DIR"
stamp=$(date +%Y%m%d-%H%M%S)
file="$OUT/te-$stamp.dump"
umask 077
docker compose -p te-verifier -f compose.yml -f deploy/server/compose.server.yml \
  exec -T postgres pg_dump -U te_migrator -d te -Fc > "$file.partial"
mv "$file.partial" "$file"
ls -1t "$OUT"/te-*.dump | tail -n +8 | xargs -r rm -f
echo "$(date -Is) backup $file ($(du -h "$file" | cut -f1)), kept $(ls -1 "$OUT"/te-*.dump | wc -l)"
