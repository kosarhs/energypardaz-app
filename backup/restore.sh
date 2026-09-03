#!/bin/sh
# Restores ONE gzip-compressed backup (created by backup.sh) back into the
# database. See docs/DEPLOYMENT_CHECKLIST.md's "Restoring from a backup"
# section for the full walkthrough - read that first, this script assumes
# you already understand this OVERWRITES existing data.
#
# Usage (run from inside the "backup" container - see the checklist):
#   docker compose -f docker-compose.production.yml exec backup \
#       /usr/local/bin/restore.sh /backups/energypardaz_2026-08-10_0300.sql.gz
set -eu

if [ "$#" -ne 1 ]; then
    echo "Usage: restore.sh <path-to-backup.sql.gz>" >&2
    echo "Example: restore.sh /backups/energypardaz_2026-08-10_0300.sql.gz" >&2
    echo "(run 'ls /backups' first to see the exact available filenames)" >&2
    exit 1
fi

DUMP_FILE="$1"
if [ ! -f "$DUMP_FILE" ]; then
    echo "File not found: $DUMP_FILE" >&2
    exit 1
fi

echo "About to restore '${DUMP_FILE}' into database '${POSTGRES_DB}' on host '${POSTGRES_HOST:-postgres}'."
echo "This OVERWRITES any existing rows in tables the dump also contains data for."
printf "Type 'yes' (without quotes) to continue, anything else to cancel: "
read -r CONFIRM
CONFIRM=$(printf '%s' "$CONFIRM" | tr -d '\r\n')
if [ "$CONFIRM" != "yes" ]; then
    echo "Cancelled - nothing was changed."
    exit 1
fi

gunzip -c "$DUMP_FILE" | PGPASSWORD="$POSTGRES_PASSWORD" psql \
    --host="${POSTGRES_HOST:-postgres}" \
    --port="${POSTGRES_PORT:-5432}" \
    --username="$POSTGRES_USER" \
    --set=ON_ERROR_STOP=1 \
    "$POSTGRES_DB"

echo "Restore finished successfully."
