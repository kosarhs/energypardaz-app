# Production-only helper container - see docs/DEPLOYMENT_CHECKLIST.md
# ("Automated backups") and docker-compose.production.yml.
#
# Based on the SAME postgres:15-alpine image as the real database server
# (not a generic Debian/Alpine + a separately-installed postgresql-client
# package) specifically so `pg_dump`'s version always exactly matches the
# server's own version - a version mismatch between pg_dump and the server
# it's dumping is a common, easy-to-miss source of subtly broken backups.
#
# This container's own ENTRYPOINT below completely replaces the base
# image's normal "start a Postgres server" behavior - it never runs a
# database server itself, it only reuses the image's bundled pg_dump/psql
# client binaries.
FROM postgres:15-alpine

RUN apk add --no-cache dcron tzdata

COPY backup.sh /usr/local/bin/backup.sh
COPY restore.sh /usr/local/bin/restore.sh
COPY entrypoint.sh /entrypoint.sh

# Strips any Windows-style CRLF line endings before anything else - these
# scripts get edited from all sorts of editors/OSes over the project's
# life, and a CRLF'd shebang line (`#!/bin/sh\r`) fails with a confusing
# "no such file or directory" instead of a clear syntax error, which is
# what actually happened and got caught while testing this exact image.
RUN sed -i 's/\r$//' /usr/local/bin/backup.sh /usr/local/bin/restore.sh /entrypoint.sh \
    && chmod +x /usr/local/bin/backup.sh /usr/local/bin/restore.sh /entrypoint.sh

# Backups land here - always a dedicated named volume in
# docker-compose.production.yml (`db_backups`), NEVER the same volume as
# the postgres service's own data directory, so a problem with one can't
# take out the other.
VOLUME /backups

ENTRYPOINT ["/entrypoint.sh"]
