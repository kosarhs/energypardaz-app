#!/bin/sh
# Runs ONE backup of the production database: pg_dump -> gzip -> prune old
# local backups. Called automatically by cron on the schedule set in
# entrypoint.sh, AND safe to run manually any time - e.g. to test it, or
# to take an extra just-in-case backup right before a risky change:
#
#   docker compose -f docker-compose.production.yml exec backup /usr/local/bin/backup.sh
#
# Every run appends exactly one SUCCESS or FAILURE line (with a timestamp)
# to backup.log in the same volume as the dumps themselves, so a
# non-developer can check "did last night's backup work?" with:
#
#   docker compose -f docker-compose.production.yml exec backup tail -20 /backups/backup.log
set -eu

BACKUP_DIR="${BACKUP_DIR:-/backups}"
LOG_FILE="${BACKUP_DIR}/backup.log"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
TIMESTAMP="$(date +%Y-%m-%d_%H%M)"
RAW_FILE="${BACKUP_DIR}/energypardaz_${TIMESTAMP}.sql"
GZ_FILE="${RAW_FILE}.gz"

mkdir -p "$BACKUP_DIR"

log() {
    printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" >>"$LOG_FILE"
}

# `--no-owner`: dumps are restored into whatever the target database's own
# postgres role is (see restore.sh) - without this, a restore onto a
# server where the original role name doesn't exist would fail outright.
if PGPASSWORD="$POSTGRES_PASSWORD" pg_dump \
        --host="${POSTGRES_HOST:-postgres}" \
        --port="${POSTGRES_PORT:-5432}" \
        --username="$POSTGRES_USER" \
        --format=plain \
        --no-owner \
        --file="$RAW_FILE" \
        "$POSTGRES_DB" 2>>"$LOG_FILE"
then
    if gzip -f "$RAW_FILE"; then
        SIZE="$(du -h "$GZ_FILE" | cut -f1)"
        log "SUCCESS backup created: $(basename "$GZ_FILE") (${SIZE})"
    else
        log "FAILURE gzip compression failed for $(basename "$RAW_FILE") - the uncompressed dump was left in place, check available disk space"
        exit 1
    fi
else
    rm -f "$RAW_FILE"
    log "FAILURE pg_dump failed - see the lines just above this one in this same log for the actual database error"
    exit 1
fi

# Retention: delete LOCAL dumps older than N days. "Local" matters - this
# only ever touches files in this container's own /backups volume, never
# an off-server copy you may have separately copied elsewhere (see the
# optional off-server upload note in docs/DEPLOYMENT_CHECKLIST.md).
DELETED_COUNT=0
for old_file in "$BACKUP_DIR"/energypardaz_*.sql.gz; do
    [ -e "$old_file" ] || continue
    if [ -n "$(find "$old_file" -mtime "+${RETENTION_DAYS}")" ]; then
        rm -f "$old_file"
        DELETED_COUNT=$((DELETED_COUNT + 1))
    fi
done
if [ "$DELETED_COUNT" -gt 0 ]; then
    log "PRUNE removed ${DELETED_COUNT} backup(s) older than ${RETENTION_DAYS} days"
fi
