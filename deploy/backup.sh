#!/usr/bin/env bash
# Write a backup of the database to deploy/backups/ and print its path.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
mkdir -p backups
file="backups/plates-$(date -u +%Y%m%dT%H%M%SZ).dump"
trap 'rm -f "$file.part"' EXIT

docker compose exec -T db pg_dump -U plates --format=custom --no-owner plates > "$file.part"
# Reading the list of contents back catches an empty or cut-off file.
docker compose exec -T db pg_restore --list < "$file.part" > /dev/null
mv "$file.part" "$file"
echo "$PWD/$file"
