#!/bin/sh
# Runs inside the affordeat-updater container (compose.updater.yaml): checks Gitea for
# new commits every CHECK_EVERY seconds and updates AffordEat when there are some.
cd "$(dirname "$0")/.."
command -v git >/dev/null 2>&1 || apk add --no-cache git >/dev/null
git config --global --add safe.directory '*'
echo "Checking for AffordEat updates every ${CHECK_EVERY:-300} s"

while true; do
    if git fetch --quiet; then
        here=$(git rev-parse HEAD)
        there=$(git rev-parse '@{u}')
        if [ "$here" != "$there" ]; then
            echo "$(date '+%Y-%m-%d %H:%M') new version $(git log -1 --format='%h %s' "$there")"
            sh tools/nas_update.sh || echo "$(date '+%Y-%m-%d %H:%M') update failed, trying again next time"
        fi
    else
        echo "$(date '+%Y-%m-%d %H:%M') can't reach Gitea, trying again next time"
    fi
    sleep "${CHECK_EVERY:-300}"
done
