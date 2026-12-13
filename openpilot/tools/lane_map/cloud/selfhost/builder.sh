#!/bin/sh
# Runs build.py against the host forever: new drives every BUILD_INTERVAL seconds, and a joint re-solve of every
# drive once every JOINT_DAYS days (the README recommends one once in a while).
set -u
WORK=/work
STAMP="$WORK/.last_joint"
INTERVAL="${BUILD_INTERVAL:-3600}"
JOINT_S=$(( ${JOINT_DAYS:-7} * 86400 ))
mkdir -p "$WORK"

# wait for the host to answer
until python -c "import os, requests; requests.get(os.environ['LANE_MAP_HOST'] + '/v1', timeout=5).raise_for_status()" 2>/dev/null; do
  sleep 5
done

while :; do
  joint=""
  if [ ! -f "$STAMP" ] || [ $(( $(date +%s) - $(stat -c %Y "$STAMP") )) -ge "$JOINT_S" ]; then
    joint="--joint"
  fi
  echo "$(date -u +%FT%TZ) build ${joint:-(new drives)}"
  if python /src/openpilot/tools/lane_map/cloud/build.py --work "$WORK" $joint; then
    [ -n "$joint" ] && touch "$STAMP"
  else
    echo "$(date -u +%FT%TZ) build failed; retrying in ${INTERVAL}s"
  fi
  sleep "$INTERVAL"
done
