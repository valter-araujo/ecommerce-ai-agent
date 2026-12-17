#!/usr/bin/env bash
# Inside the VM, as root: tools, Docker, the runner package, the egress guard and the one-job unit.
# Idempotent. Called by create-vm.sh with RUNNER_VERSION and RUNNER_SHA256 (official hash of the release).
set -euo pipefail

: "${RUNNER_VERSION:?}" "${RUNNER_SHA256:?}"
HERE="$(cd "$(dirname "$0")" && pwd)"
RUNNER_HOME=/home/runner
RUNNER_DIR="$RUNNER_HOME/actions-runner"
NODE_MAJOR=22
ARCH="$(dpkg --print-architecture)"        # arm64 on the Mac
NODE_ARCH="${ARCH/amd64/x64}"
RUNNER_ARCH="${NODE_ARCH}"

install_packages() {
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq --no-install-recommends \
    ca-certificates curl git jq make xz-utils python3.12 python3.12-venv nftables docker.io >/dev/null
  docker --version
}

install_node() {
  local base="https://nodejs.org/dist/latest-v${NODE_MAJOR}.x" file
  if node --version 2>/dev/null | grep -q "^v${NODE_MAJOR}\."; then return; fi
  curl -fsSL -o /tmp/node-SHASUMS256.txt "$base/SHASUMS256.txt"
  file="$(awk "/linux-${NODE_ARCH}\\.tar\\.xz\$/ {print \$2}" /tmp/node-SHASUMS256.txt)"
  curl -fsSL -o "/tmp/$file" "$base/$file"
  (cd /tmp && grep " $file\$" node-SHASUMS256.txt | sha256sum -c -)
  tar -xJf "/tmp/$file" -C /usr/local --strip-components=1 --exclude='*.md' --exclude=LICENSE
  rm -f "/tmp/$file" /tmp/node-SHASUMS256.txt
  node --version
}

create_runner_user() {
  id runner >/dev/null 2>&1 || useradd --create-home --shell /bin/bash runner
  usermod -aG docker runner                   # the job drives Docker; no sudo for the runner
}

install_runner() {
  local package="actions-runner-linux-${RUNNER_ARCH}-${RUNNER_VERSION}.tar.gz"
  if [[ -x "$RUNNER_DIR/run.sh" ]] && grep -qx "$RUNNER_VERSION" "$RUNNER_DIR/.retail-version" 2>/dev/null; then return; fi
  curl -fsSL -o "/tmp/$package" "https://github.com/actions/runner/releases/download/v${RUNNER_VERSION}/${package}"
  echo "${RUNNER_SHA256}  /tmp/$package" | sha256sum -c -
  rm -rf "$RUNNER_DIR" && install -d -o runner -g runner "$RUNNER_DIR"
  sudo -u runner tar -xzf "/tmp/$package" -C "$RUNNER_DIR"
  rm -f "/tmp/$package"
  "$RUNNER_DIR/bin/installdependencies.sh" >/dev/null
  echo "$RUNNER_VERSION" > "$RUNNER_DIR/.retail-version"
}

install_services() {
  install -m 0644 "$HERE/retail-egress.nft" /etc/retail-egress.nft
  install -m 0755 "$HERE/retail-runner-job" /usr/local/libexec/retail-runner-job
  install -m 0755 "$HERE/retail-runner-clean" /usr/local/libexec/retail-runner-clean
  install -m 0644 "$HERE/retail-egress.service" "$HERE/retail-runner.service" /etc/systemd/system/
  install -d /etc/tmpfiles.d
  echo 'd /run/retail-runner 0700 runner runner -' > /etc/tmpfiles.d/retail-runner.conf
  if [[ -d /run/systemd/system ]]; then         # skipped only when tested in a plain container
    systemd-tmpfiles --create /etc/tmpfiles.d/retail-runner.conf
    systemctl daemon-reload
    systemctl enable --now docker.service retail-egress.service
  fi
}

install -d /usr/local/libexec
install_packages
install_node
create_runner_user
install_runner
install_services
echo "provisioned: runner v$RUNNER_VERSION, node $(node --version), $(python3.12 --version)"
