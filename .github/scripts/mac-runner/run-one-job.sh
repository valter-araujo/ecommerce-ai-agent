#!/usr/bin/env bash
# Runs ONE GitHub Actions job as the macOS user ci-runner, then exits. Called by loop.sh through sudo.
# Installed owned by root at /usr/local/libexec/retail-ci-run-one-job, so a job cannot change it.
# Reads the single-use JIT config from stdin. Guide: docs/ci-runner-mac.md.
set -euo pipefail

RUNNER_DIR="/Users/ci-runner/actions-runner"
COLIMA=/opt/homebrew/bin/colima
export PATH="/opt/homebrew/bin:$PATH"           # sudo resets PATH; colima needs limactl and docker

ensure_docker() {
  "$COLIMA" status >/dev/null 2>&1 || "$COLIMA" start --cpu 2 --memory 4 --disk 30
}

jit_config="$(cat)"
[[ -n "$jit_config" ]] || { echo "no JIT config on stdin" >&2; exit 2; }

cd "$RUNNER_DIR"
rm -rf _work                                       # every job starts from an empty work folder
ensure_docker
exec ./run.sh --jitconfig "$jit_config"
