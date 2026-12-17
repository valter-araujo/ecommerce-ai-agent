#!/usr/bin/env bash
# CI runner loop on the Mac: one EPHEMERAL just-in-time (JIT) runner per job. Guide: docs/ci-runner-mac.md.
# Runs in Valter's own macOS account, where `gh` is logged in; the job itself runs as the user ci-runner
# (through sudo, allowed only for run-one-job.sh), so job code never sees the gh login.
# There is no registration token: GitHub returns a single-use JIT config bound to one runner, which ends
# after one job and is removed by GitHub. Stop with Ctrl-C: an unused runner is deleted on the way out.
set -uo pipefail

REPO="${CI_REPO:-valter-araujo/ecommerce-ai-agent}"
LABEL="${CI_RUNNER_LABEL:-retail-mac}"           # must match the repository variable CI_RUNNER
RUNNER_USER="${CI_RUNNER_USER:-ci-runner}"
ONE_JOB="${CI_ONE_JOB:-/usr/local/libexec/retail-ci-run-one-job}"
RETRY_SECONDS=30

runner_id=""

delete_unused_runner() {
  if [[ -n "$runner_id" ]]; then
    gh api -X DELETE "repos/$REPO/actions/runners/$runner_id" >/dev/null 2>&1 || true
    echo "deleted unused runner $runner_id"
  fi
  runner_id=""
}

new_jit_runner() {
  gh api -X POST "repos/$REPO/actions/runners/generate-jitconfig" \
    -f name="retail-mac-$(date -u +%Y%m%dT%H%M%SZ)" -F runner_group_id=1 \
    -f 'labels[]=self-hosted' -f 'labels[]=macOS' -f 'labels[]=ARM64' -f "labels[]=$LABEL" \
    -f work_folder=_work
}

serve_one_job() {
  local response
  response="$(new_jit_runner)" || { echo "could not create a JIT runner; retry in ${RETRY_SECONDS}s"; return 1; }
  runner_id="$(jq -r '.runner.id' <<< "$response")"
  echo "$(date '+%H:%M:%S') runner $runner_id waiting for a job (label $LABEL)"
  if jq -r '.encoded_jit_config' <<< "$response" | sudo -n -H -u "$RUNNER_USER" "$ONE_JOB"; then
    runner_id=""                                  # used: GitHub removes an ephemeral runner after its job
  else
    delete_unused_runner
    return 1
  fi
}

trap 'delete_unused_runner; exit 0' INT TERM

while true; do
  serve_one_job || sleep "$RETRY_SECONDS"
done
