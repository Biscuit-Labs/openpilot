#!/bin/sh
# Ship the lane-map host and builder to a Docker server and (re)start them with docker compose.
#
#   openpilot/tools/lane_map/cloud/selfhost/deploy.sh [user@server] [remote dir]
#
# Defaults: root@192.168.2.250 and /mnt/nvme/docker/containers/lane-map. Run it again after changing the lane_map
# code: the image is rebuilt with the new code; ./data, ./work and .env on the server are kept.
set -eu
TARGET="${1:-root@192.168.2.250}"
DIR="${2:-/mnt/nvme/docker/containers/lane-map}"
HERE="$(cd "$(dirname "$0")" && pwd)"
OP="$(cd "$HERE/../../../.." && pwd)"   # the openpilot package (…/openpilot/openpilot)

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
cp "$HERE/server.py" "$HERE/builder.sh" "$HERE/Dockerfile" "$HERE/docker-compose.yml" "$HERE/.dockerignore" "$STAGE/"
cp -R "$HERE/web" "$STAGE/"
mkdir -p "$STAGE/web/galaxy"   # the web map draws with Galaxy's own map code
cp "$OP/starpilot/galaxy/web/js/lane-map.js" "$OP/starpilot/galaxy/web/js/navigation-map.js" "$STAGE/web/galaxy/"
mkdir -p "$STAGE/src/openpilot/starpilot" "$STAGE/src/openpilot/tools"
touch "$STAGE/src/openpilot/__init__.py" "$STAGE/src/openpilot/starpilot/__init__.py" "$STAGE/src/openpilot/tools/__init__.py"
cp -R "$OP/starpilot/lane_map" "$STAGE/src/openpilot/starpilot/"
cp -R "$OP/tools/lane_map" "$STAGE/src/openpilot/tools/"
# the log schema, to read qlogs with; not the libraries beside it
mkdir -p "$STAGE/src/openpilot/cereal/include" "$STAGE/src/opendbc/car/include"
cp "$OP"/cereal/__init__.py "$OP"/cereal/*.capnp "$STAGE/src/openpilot/cereal/"
cp "$OP"/cereal/include/*.capnp "$STAGE/src/openpilot/cereal/include/"
cp "$OP"/../opendbc_repo/opendbc/car/*.capnp "$STAGE/src/opendbc/car/"
cp "$OP"/../opendbc_repo/opendbc/car/include/*.capnp "$STAGE/src/opendbc/car/include/"
touch "$STAGE/src/opendbc/__init__.py"
find "$STAGE/src" \( -name __pycache__ -o -name tests -o -name worker -o -name selfhost \) -prune -exec rm -rf {} +

echo "shipping to $TARGET:$DIR"
COPYFILE_DISABLE=1 tar -C "$STAGE" -czf - . | ssh "$TARGET" "
  set -eu
  mkdir -p '$DIR' && cd '$DIR'
  rm -rf src web
  tar -xzf - --no-same-owner
  mkdir -p data work && chown 1000:1000 data work
  if [ ! -f .env ]; then
    umask 077
    printf 'ADMIN_TOKEN=%s\nALLOW_DONGLES=*\nLANE_MAP_PORT=8790\nBUILD_INTERVAL=3600\nJOINT_DAYS=7\n' \"\$(openssl rand -hex 32)\" > .env
    echo 'wrote .env with a new ADMIN_TOKEN'
  fi
  docker compose up -d --build --remove-orphans
  docker compose ps
"
