#!/bin/sh
# Copy the production database and all stored files into one dated folder.
#   deployment/infrastructure/backup.sh /path/to/backups
# The database is copied first: every file it refers to already exists by then, and files are never changed.
set -eu
target="${1:?give a folder for the backups}/$(date -u +%Y%m%d-%H%M%S)"
cd "$(dirname "$0")/../.."
compose="docker compose -f docker-compose.prod.yml --env-file .env.prod"
mkdir -p "$target"
# The settings file is not copied: it holds the secrets. Keep it somewhere safe yourself.
$compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > "$target/database.dump"
$compose exec -T storage tar -C /data -cf - . > "$target/files.tar"
$compose exec -T db pg_restore --list < "$target/database.dump" > /dev/null
tar -tf "$target/files.tar" > /dev/null
echo "$target: $(du -sh "$target" | cut -f1), both files can be read back"
