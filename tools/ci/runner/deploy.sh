#!/bin/sh
# Install or update the self-hosted GitHub Actions runners on a Docker server.
#
#   tools/ci/runner/deploy.sh [user@server] [remote dir]
#
# Defaults: root@192.168.2.250 and /mnt/nvme/docker/containers/openpilot-ci. The server's .env and secrets/ are kept.
# Runners that are busy finish their job on the old image; idle ones are replaced as they are used.
set -eu
TARGET="${1:-root@192.168.2.250}"
DIR="${2:-/mnt/nvme/docker/containers/openpilot-ci}"
cd "$(dirname "$0")"

COPYFILE_DISABLE=1 tar -czf - Dockerfile Dockerfile.dispatcher Dockerfile.emulation dispatcher.py docker-compose.yml | ssh "$TARGET" "
  set -eu
  mkdir -p '$DIR' && chmod 700 '$DIR' && cd '$DIR'
  tar -xzf - --no-same-owner 2>/dev/null
  [ -f .env ] || printf 'GITHUB_REPO=Biscuit-Labs/openpilot\nX64_RUNNERS=8\nX64_CORES=4\nARM64_RUNNERS=0\nRUNNER_MEMORY=14g\nRUNNER_DISK=40G\n' > .env
  [ -f secrets/github_token ] || (umask 077; mkdir -p secrets; : > secrets/github_token)
  docker build -q -t openpilot-ci-runner:x64 --platform linux/amd64 .
  if [ \"\$(sed -n 's/^ARM64_RUNNERS=//p' .env)\" -gt 0 ]; then
    docker compose --profile arm64 up -d --build emulation
    until docker run --rm --platform linux/arm64 alpine:3.22 true 2>/dev/null; do sleep 1; done
    docker build -q -t openpilot-ci-runner:arm64 --platform linux/arm64 .
  fi
  docker compose up -d --build dispatcher
  docker compose ps
"
