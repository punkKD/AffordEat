#!/bin/sh
# Updates AffordEat on the NAS: gets the latest code from Gitea, then rebuilds and
# restarts it. Run it from anywhere inside the NAS's copy of the project:
#
#     sudo sh tools/nas_update.sh            update now
#     sudo sh tools/nas_update.sh auto-on    update by itself whenever Gitea has news
#     sudo sh tools/nas_update.sh auto-off   stop updating by itself
#
# Your data (nas-data/), Tailscale login (tailscale-state/) and keys (.env) are not in
# git, so updating never touches them.
set -e
cd "$(dirname "$0")/.."

# docker compose (newer) or docker-compose (older NAS firmware)
if docker compose version >/dev/null 2>&1; then
    compose="docker compose"
else
    compose="docker-compose"
fi

# the updater container (compose.updater.yaml), which runs this script by itself
case "$1" in
    auto-on)
        AFFORDEAT_DIR="$(pwd -P)" $compose -f compose.updater.yaml -p affordeat-updater up -d
        echo "AffordEat now updates itself within 5 minutes of a push to Gitea."
        echo "See what it does: sudo docker logs affordeat-updater"
        exit 0 ;;
    auto-off)
        AFFORDEAT_DIR="$(pwd -P)" $compose -f compose.updater.yaml -p affordeat-updater down
        echo "Automatic updates are off. Update by hand with: sudo sh tools/nas_update.sh"
        exit 0 ;;
esac

# git: the NAS's own if it has one, otherwise a small git container
if command -v git >/dev/null 2>&1; then
    git pull --ff-only
else
    docker run --rm -v "$PWD":/git -w /git alpine/git -c safe.directory='*' pull --ff-only
fi

$compose -f compose.server.yaml -p affordeat up -d --build
docker image prune -f >/dev/null          # drop the old version's image
echo
echo "AffordEat updated. Latest log lines:"
$compose -f compose.server.yaml -p affordeat logs --tail 15 affordeat
