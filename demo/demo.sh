#!/usr/bin/env bash
# A local demo with made-up training history, separate from any other data.
#   demo/demo.sh up       build, start and fill it: http://localhost:8080 (demo@example.com / demo-barbell)
#   demo/demo.sh stop     stop it and keep its data
#   demo/demo.sh delete   remove it with its data
set -euo pipefail
cd "$(dirname "$0")/.."
compose() {
  docker compose -p plates-demo --env-file demo/demo.env \
    -f deploy/compose.yaml -f demo/compose.yaml "$@"
}
case "${1:-}" in
  up)
    [[ -d frontend/node_modules ]] || (cd frontend && npm ci)
    (cd frontend && VITE_API_URL=http://localhost:8010 npm run build)
    compose up -d --build --wait
    python3 demo/seed.py
    ;;
  stop) compose stop ;;
  delete) compose down -v ;;
  *) sed -n '2,5s/^# *//p' "$0"; exit 1 ;;
esac
