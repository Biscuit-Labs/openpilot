#!/bin/sh
# Runs build.py against the host forever: new drives every BUILD_INTERVAL seconds, and a joint re-solve of every
# drive once every JOINT_DAYS days (the README recommends one once in a while).
set -u
WORK=/work
STAMP="$WORK/.last_joint"
CHANGED_STAMP="$WORK/.last_upload"
INTERVAL="${BUILD_INTERVAL:-3600}"
JOINT_S=$(( ${JOINT_DAYS:-7} * 86400 ))
mkdir -p "$WORK"

STOP=0
trap 'STOP=1' TERM INT

# wait for the host to answer
until [ "$STOP" -ne 0 ] || python -c "import os, requests; requests.get(os.environ['LANE_MAP_HOST'] + '/v1', timeout=5).raise_for_status()" 2>/dev/null; do
  sleep 5 &
  wait $! || true
done

while [ "$STOP" -eq 0 ]; do
  joint=""
  if [ -f "$WORK/.joint" ]; then
    joint="--joint"
  elif [ ! -f "$STAMP" ] || [ $(( $(date +%s) - $(stat -c %Y "$STAMP") )) -ge "$JOINT_S" ]; then
    # Only run the scheduled weekly joint re-solve when new uploads arrived since the last joint build
    if [ ! -f "$STAMP" ] || [ ! -f "$CHANGED_STAMP" ] || [ "$CHANGED_STAMP" -nt "$STAMP" ]; then
      joint="--joint"
    fi
  fi
  echo "$(date -u +%FT%TZ) build ${joint:-(new drives)}"
  before_list=""
  if [ -d "$WORK/uploads" ]; then
    before_list=$(find "$WORK/uploads" -name '*.npz' | wc -l)
  fi
  if nice -n 10 python /src/openpilot/tools/lane_map/cloud/build.py --work "$WORK" $joint; then
    after_list=""
    if [ -d "$WORK/uploads" ]; then
      after_list=$(find "$WORK/uploads" -name '*.npz' | wc -l)
    fi
    if [ -n "$before_list" ] && [ "$after_list" != "$before_list" ]; then
      touch "$CHANGED_STAMP"
    fi
    [ -n "$joint" ] && touch "$STAMP"
  else
    echo "$(date -u +%FT%TZ) build failed; retrying in ${INTERVAL}s"
  fi
  [ "$STOP" -ne 0 ] && break
  sleep "$INTERVAL" &
  wait $! || true
done
