#!/usr/bin/env bash
# Write a backup of the database to deploy/backups/ and print its path.
# KEEP=14 ./backup.sh also deletes all but the newest 14 (for cron).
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

if [[ -n ${KEEP:-} ]]; then
  # The names hold the time, so sorting them puts the newest first.
  ls -1r backups/plates-[0-9]*T[0-9]*Z.dump | tail -n "+$((KEEP + 1))" | xargs -r rm --
fi
