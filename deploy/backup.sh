#!/usr/bin/env bash
# Daily backup: PostgreSQL dump + copy of the uploads volume.
#
# Usage (from cron, as a user allowed to run docker):
#   0 3 * * * cd /opt/interview-trainer && ./deploy/backup.sh >> backups/backup.log 2>&1
#
# Environment (all optional):
#   BACKUP_DIR      target directory            (default: ./backups)
#   KEEP_DAYS       delete backups older than   (default: 14)
#   COMPOSE_FILES   compose -f arguments        (default: -f docker-compose.yml)
#   UPLOADS_VOLUME  docker volume with files    (default: <project>_uploads)
set -euo pipefail

cd "$(dirname "$0")/.."
BACKUP_DIR="${BACKUP_DIR:-$PWD/backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"
COMPOSE_FILES="${COMPOSE_FILES:--f docker-compose.yml}"
PROJECT="${COMPOSE_PROJECT_NAME:-$(basename "$PWD")}"
UPLOADS_VOLUME="${UPLOADS_VOLUME:-${PROJECT}_uploads}"
STAMP="$(date +%Y-%m-%d_%H%M%S)"

mkdir -p "$BACKUP_DIR"
echo "[$(date -Is)] backup started: $STAMP"

# 1. Database. Written to a temp name first so that a failed dump never
#    leaves a truncated file that looks like a good backup.
DB_FILE="$BACKUP_DIR/db-$STAMP.sql.gz"
# shellcheck disable=SC2086
docker compose $COMPOSE_FILES exec -T db \
    pg_dump -U app --no-owner app | gzip > "$DB_FILE.tmp"
mv "$DB_FILE.tmp" "$DB_FILE"

# 2. Uploaded files (named volume, mounted read-only).
if docker volume inspect "$UPLOADS_VOLUME" > /dev/null 2>&1; then
    FILES_ARCHIVE="uploads-$STAMP.tar.gz"
    docker run --rm \
        -v "$UPLOADS_VOLUME":/data:ro \
        -v "$BACKUP_DIR":/backup \
        alpine tar czf "/backup/$FILES_ARCHIVE.tmp" -C /data .
    mv "$BACKUP_DIR/$FILES_ARCHIVE.tmp" "$BACKUP_DIR/$FILES_ARCHIVE"
else
    echo "ERROR: volume $UPLOADS_VOLUME not found (set UPLOADS_VOLUME)" >&2
    exit 1
fi

# 3. Retention.
find "$BACKUP_DIR" -maxdepth 1 -type f \
    \( -name 'db-*.sql.gz' -o -name 'uploads-*.tar.gz' \) \
    -mtime +"$KEEP_DAYS" -delete

echo "[$(date -Is)] backup finished: $(du -sh "$BACKUP_DIR" | cut -f1) total"
