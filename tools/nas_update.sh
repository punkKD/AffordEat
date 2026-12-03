#!/bin/sh
# Updates AffordEat on the NAS: gets the latest code from Gitea, then rebuilds and
# restarts it. Run it from anywhere inside the NAS's copy of the project:
#
#     sudo sh tools/nas_update.sh
#
# Your data (nas-data/), Tailscale login (tailscale-state/) and keys (.env) are not in
# git, so updating never touches them.
set -e
cd "$(dirname "$0")/.."

# git: the NAS's own if it has one, otherwise a small git container
if command -v git >/dev/null 2>&1; then
    git pull --ff-only
else
    docker run --rm -v "$PWD":/git -w /git alpine/git -c safe.directory='*' pull --ff-only
fi

# docker compose (newer) or docker-compose (older NAS firmware)
if docker compose version >/dev/null 2>&1; then
    compose="docker compose"
else
    compose="docker-compose"
fi

$compose -f compose.server.yaml -p affordeat up -d --build
docker image prune -f >/dev/null          # drop the old version's image
echo
echo "AffordEat updated. Latest log lines:"
$compose -f compose.server.yaml -p affordeat logs --tail 15 affordeat
