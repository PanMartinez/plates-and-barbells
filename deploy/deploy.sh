#!/usr/bin/env bash
# Update the API on the server to what is on GitHub's main branch. Run it on your computer:
#   deploy/deploy.sh            deploy main if it changed since the last deploy
#   deploy/deploy.sh --force    rebuild and start even if it did not
# The app itself is deployed by Vercel on every push. SSH_TARGET and APP_DIR can be overridden.
set -euo pipefail
cd "$(dirname "$0")/.."
target="${SSH_TARGET:-dance-system}"
dir="${APP_DIR:-/home/deploy/plates}"
case "${1:-}" in
  '') force=0 ;;
  --force) force=1 ;;
  *) sed -n '2,5s/^# *//p' "$0"; exit 1 ;;
esac

git fetch --quiet origin main
[[ -z $(git status --porcelain --untracked-files=no) ]] || echo "Note: uncommitted changes are not deployed."
[[ -z $(git log --oneline origin/main..HEAD) ]] || echo "Note: commits that are not on GitHub's main are not deployed."

# Quoted, so everything below runs on the server. It is a function so that bash has read all of it
# before a command could take the rest as its input.
ssh "$target" bash -s -- "$dir" "$force" <<'REMOTE'
set -euo pipefail
main() {
  cd "$1/deploy"
  git fetch --quiet origin main
  # Set only after a successful deploy, so a failed one is tried again.
  local new old
  new=$(git rev-parse origin/main)
  old=$(git rev-parse --quiet --verify refs/deployed/main || true)
  if [[ $new == "$old" && $2 == 0 ]]; then
    echo "Already up to date: $(git log -1 --format='%h %s' "$new")"
    return
  fi

  git merge --quiet --ff-only origin/main
  echo "Deploying $(git log -1 --format='%h %s')"
  # The old version keeps running until the new image is built and the data is backed up.
  docker compose build --quiet
  echo "Backup: $(./backup.sh)"
  if ! docker compose up -d --wait --quiet-pull; then
    docker compose logs --tail=40 plates-api
    echo "The API did not start. The backup above holds the data from before this deploy." >&2
    return 1
  fi
  git update-ref refs/deployed/main "$new"
  docker compose ps --format 'table {{.Service}}\t{{.Status}}'
}
main "$@" </dev/null
REMOTE

host=$(ssh "$target" "sed -n 's/^API_HOST=//p' '$dir/deploy/.env'")
curl -fsS --max-time 15 --retry 3 --retry-all-errors "https://$host/health" >/dev/null
echo "https://$host is healthy"
