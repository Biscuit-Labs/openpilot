# One GitHub Actions job runs in one container of this image, then the container is removed.
FROM ubuntu:24.04

ARG TARGETARCH
ARG RUNNER_VERSION=2.339.1
ARG RUNNER_SHA256_amd64=54f810059f43463d2caf9d57fec2fc04fab8f57fd207c6d77be57ff7f07ba11f
ARG RUNNER_SHA256_arm64=e281e58381a03c67a5f4387b0323ac57c879e24872a46e14570b1ef0690f49d0

ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 ImageOS=ubuntu24
# What the workflows expect from GitHub's own ubuntu-24.04 image, including tools/setup_dependencies.sh's packages.
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential ca-certificates clang cmake curl dbus file git git-lfs iproute2 iputils-ping jq \
      libcurl4-openssl-dev libicu74 libssl3t64 libzmq5 locales ninja-build openjdk-17-jdk-headless openssh-client \
      pkg-config procps python3 python3-dev python3-pip python3-venv rsync shellcheck sqlite3 sudo unzip wget \
      wl-clipboard xclip xvfb xxd xz-utils zip zlib1g-dev zstd \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 1001 --shell /bin/bash runner \
 && echo 'runner ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/runner

# Browser tests drive Chrome through the matching chromedriver. Google ships Chrome for Linux on amd64 only.
RUN [ "$TARGETARCH" != amd64 ] || { set -e; \
      curl -fsSL -o /tmp/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb; \
      apt-get update; apt-get install -y --no-install-recommends /tmp/chrome.deb fonts-liberation; \
      version="$(dpkg-query -W -f='${Version}' google-chrome-stable | sed 's/-.*//')"; \
      curl -fsSL -o /tmp/driver.zip "https://storage.googleapis.com/chrome-for-testing-public/$version/linux64/chromedriver-linux64.zip"; \
      unzip -jq /tmp/driver.zip '*/chromedriver' -d /usr/local/bin; chmod 755 /usr/local/bin/chromedriver; \
      rm -rf /tmp/chrome.deb /tmp/driver.zip /var/lib/apt/lists/*; }

WORKDIR /home/runner/actions
RUN case "$TARGETARCH" in \
      amd64) arch=x64; sum="$RUNNER_SHA256_amd64" ;; \
      arm64) arch=arm64; sum="$RUNNER_SHA256_arm64" ;; \
    esac \
 && curl -fsSL -o /tmp/runner.tgz "https://github.com/actions/runner/releases/download/v${RUNNER_VERSION}/actions-runner-linux-${arch}-${RUNNER_VERSION}.tar.gz" \
 && echo "$sum  /tmp/runner.tgz" | sha256sum -c - \
 && tar -xzf /tmp/runner.tgz && rm /tmp/runner.tgz && chown -R runner:runner /home/runner

USER runner
