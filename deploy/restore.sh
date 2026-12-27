#!/usr/bin/env bash
# Replace the database with a backup: ./restore.sh backups/plates-<time>.dump
# The backup is loaded next to the live database first, so a bad file changes nothing.
set -euo pipefail
[[ $# -eq 1 && -f $1 ]] || { echo "Usage: $0 <file.dump>" >&2; exit 1; }
dump="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
cd "$(dirname "$0")"

read -r -p "Replace ALL current data with $(basename "$dump")? Type 'restore': " answer
[[ $answer == restore ]] || { echo "Nothing changed."; exit 1; }

sql() { docker compose exec -T db psql -U plates -d postgres -qv ON_ERROR_STOP=1 "$@"; }

echo "Backing up the current data first:"
./backup.sh

sql -c 'DROP DATABASE IF EXISTS plates_restore' -c 'CREATE DATABASE plates_restore'
docker compose exec -T db pg_restore -U plates -d plates_restore --no-owner --exit-on-error < "$dump"

# Whatever happens from here on, start the API again. It also applies newer migrations.
trap 'docker compose up -d --wait plates-api' EXIT
docker compose stop plates-api
sql -c 'DROP DATABASE IF EXISTS plates_old'
sql --single-transaction \
  -c 'ALTER DATABASE plates RENAME TO plates_old' \
  -c 'ALTER DATABASE plates_restore RENAME TO plates'
sql -c 'DROP DATABASE plates_old'
echo "Restored."
