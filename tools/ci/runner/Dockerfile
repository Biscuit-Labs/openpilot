# One GitHub Actions job runs in one container of this image, then the container is removed.
FROM ubuntu:24.04

ARG TARGETARCH
ARG RUNNER_VERSION=2.339.1
ARG RUNNER_SHA256_amd64=54f810059f43463d2caf9d57fec2fc04fab8f57fd207c6d77be57ff7f07ba11f
ARG RUNNER_SHA256_arm64=e281e58381a03c67a5f4387b0323ac57c879e24872a46e14570b1ef0690f49d0

ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 ImageOS=ubuntu24
# What the workflows expect from GitHub's own ubuntu-24.04 image, including tools/setup_dependencies.sh's packages.
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential ca-certificates curl file git git-lfs jq libcurl4-openssl-dev libicu74 libssl3t64 libzmq5 locales \
      pkg-config python3 python3-dev python3-pip python3-venv rsync sudo unzip wget wl-clipboard xclip xz-utils \
      zip zlib1g-dev zstd \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 1001 --shell /bin/bash runner \
 && echo 'runner ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/runner

WORKDIR /home/runner/actions
RUN case "$TARGETARCH" in \
      amd64) arch=x64; sum="$RUNNER_SHA256_amd64" ;; \
      arm64) arch=arm64; sum="$RUNNER_SHA256_arm64" ;; \
    esac \
 && curl -fsSL -o /tmp/runner.tgz "https://github.com/actions/runner/releases/download/v${RUNNER_VERSION}/actions-runner-linux-${arch}-${RUNNER_VERSION}.tar.gz" \
 && echo "$sum  /tmp/runner.tgz" | sha256sum -c - \
 && tar -xzf /tmp/runner.tgz && rm /tmp/runner.tgz && chown -R runner:runner /home/runner

USER runner
