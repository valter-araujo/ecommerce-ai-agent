#!/usr/bin/env bash
# Create and provision the CI VM "retail-ci" on the Mac (Lima, Ubuntu 24.04 arm64). No sudo on macOS.
# Separate from any other Lima VM on the Mac. Guide: docs/ci-runner-mac.md.
#   .github/scripts/runner-vm/create-vm.sh            create, start and provision (refuses if it exists)
#   .github/scripts/runner-vm/create-vm.sh provision  provision again an existing VM (idempotent)
set -euo pipefail

VM="${CI_VM:-retail-ci}"
CPUS="${CI_VM_CPUS:-2}"
MEMORY_GIB="${CI_VM_MEMORY_GIB:-4}"
DISK_GIB="${CI_VM_DISK_GIB:-30}"
HERE="$(cd "$(dirname "$0")" && pwd)"
STAGE=/tmp/retail-ci-provision

# No shared folders, no port forwards, no SSH agent: the VM sees nothing of the Mac.
LIMA_SETTINGS='.ssh.loadDotSSHPubKeys = false | .ssh.forwardAgent = false | .ssh.forwardX11 = false
| .portForwards = [
    {"guestIP": "0.0.0.0", "guestIPMustBeZero": false, "guestPortRange": [1, 65535], "proto": "any", "ignore": true},
    {"guestIP": "127.0.0.1", "guestPortRange": [1, 65535], "proto": "any", "ignore": true},
    {"guestIP": "::", "guestIPMustBeZero": false, "guestPortRange": [1, 65535], "proto": "any", "ignore": true}]'

require_tools() {
  local tool
  for tool in limactl gh jq; do
    command -v "$tool" >/dev/null || { echo "missing $tool (brew install $tool)" >&2; exit 1; }
  done
}

vm_exists() {
  limactl list --quiet 2>/dev/null | grep -qx "$VM"
}

create() {
  if vm_exists; then
    echo "VM $VM already exists; to provision it again: $0 provision" >&2
    exit 1
  fi
  limactl create --tty=false --name "$VM" --vm-type vz --arch aarch64 \
    --cpus "$CPUS" --memory "$MEMORY_GIB" --disk "$DISK_GIB" --mount-none --containerd none \
    --set "$LIMA_SETTINGS" template:ubuntu-24.04
  limactl start --tty=false "$VM"
}

# Latest runner release and its official SHA-256 (from the release notes), read now; never pinned here.
runner_release() {
  local body
  RUNNER_VERSION="$(gh api repos/actions/runner/releases/latest --jq .tag_name | sed 's/^v//')"
  body="$(gh api "repos/actions/runner/releases/tags/v${RUNNER_VERSION}" --jq .body)"
  RUNNER_SHA256="$(sed -n 's/.*<!-- BEGIN SHA linux-arm64 -->\([0-9a-f]\{64\}\)<!-- END SHA linux-arm64 -->.*/\1/p' <<< "$body")"
  [[ -n "$RUNNER_SHA256" ]] || { echo "no linux-arm64 SHA-256 in the notes of runner v$RUNNER_VERSION" >&2; exit 1; }
  echo "runner v$RUNNER_VERSION sha256 $RUNNER_SHA256"
}

provision() {
  runner_release
  limactl shell --workdir / "$VM" -- rm -rf "$STAGE"
  limactl copy --recursive "$HERE/vm" "$VM:$STAGE"
  limactl shell --workdir / "$VM" -- sudo RUNNER_VERSION="$RUNNER_VERSION" RUNNER_SHA256="$RUNNER_SHA256" \
    bash "$STAGE/provision.sh"
}

require_tools
case "${1:-create}" in
  create) create; provision ;;
  provision) provision ;;
  *) echo "usage: $0 [create|provision]" >&2; exit 2 ;;
esac
