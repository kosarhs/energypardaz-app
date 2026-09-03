#!/bin/sh
# Container entrypoint - builds the crontab from environment variables,
# then runs cron in the foreground forever (so `docker compose ps` shows
# this container as running, and `docker compose logs backup` shows cron's
# own activity log).
set -eu

CRON_SCHEDULE="${BACKUP_CRON:-0 3 * * *}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"

# A cron job does NOT inherit this container's own environment variables
# (cron always starts each job with a fresh, near-empty environment) - so
# every variable backup.sh needs is written directly into the crontab file
# itself below, rather than relying on `docker-compose`'s `environment:`
# still being visible hours later when the schedule actually fires.
{
    echo "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    echo "POSTGRES_USER=${POSTGRES_USER}"
    echo "POSTGRES_PASSWORD=${POSTGRES_PASSWORD}"
    echo "POSTGRES_DB=${POSTGRES_DB}"
    echo "POSTGRES_HOST=${POSTGRES_HOST:-postgres}"
    echo "POSTGRES_PORT=${POSTGRES_PORT:-5432}"
    echo "BACKUP_DIR=${BACKUP_DIR:-/backups}"
    echo "BACKUP_RETENTION_DAYS=${RETENTION_DAYS}"
    echo "${CRON_SCHEDULE} /usr/local/bin/backup.sh"
} >/etc/crontabs/root

echo "[backup] starting - schedule '${CRON_SCHEDULE}', retention ${RETENTION_DAYS} days, timezone ${TZ:-UTC}"
echo "[backup] to trigger one backup right now instead of waiting for the schedule, run:"
echo "[backup]   docker compose -f docker-compose.production.yml exec backup /usr/local/bin/backup.sh"

exec crond -f -l 8
