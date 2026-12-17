#!/usr/bin/env bash
# CI loop on the Mac, in Valter's own account (where `gh` is logged in): one EPHEMERAL just-in-time (JIT)
# runner per job, run inside the VM retail-ci. The gh login never enters the VM; the VM only gets a
# single-use JIT config, in tmpfs, deleted before the job starts. Stop with Ctrl-C: an unused runner is
# deleted on the way out. Guide: docs/ci-runner-mac.md.
set -uo pipefail

REPO="${CI_REPO:-valter-araujo/ecommerce-ai-agent}"
VM="${CI_VM:-retail-ci}"
LABEL="${CI_RUNNER_LABEL:-retail-ci}"            # must match the repository variable CI_RUNNER
RETRY_SECONDS=30

runner_id=""

vm() {
  limactl shell --workdir / "$VM" -- "$@"
}

delete_unused_runner() {
  if [[ -n "$runner_id" ]]; then
    gh api -X DELETE "repos/$REPO/actions/runners/$runner_id" >/dev/null 2>&1 || true
    echo "deleted unused runner $runner_id"
  fi
  runner_id=""
}

stop() {
  vm sudo systemctl stop retail-runner.service </dev/null >/dev/null 2>&1 || true
  delete_unused_runner
  exit 0
}

new_jit_runner() {
  gh api -X POST "repos/$REPO/actions/runners/generate-jitconfig" \
    -f name="retail-ci-$(date -u +%Y%m%dT%H%M%SZ)" -F runner_group_id=1 \
    -f 'labels[]=self-hosted' -f 'labels[]=Linux' -f 'labels[]=ARM64' -f "labels[]=$LABEL" \
    -f work_folder=_work
}

hand_to_vm() {
  jq -r '.encoded_jit_config' | vm sudo -u runner sh -c 'umask 077; cat > /run/retail-runner/jit'
}

serve_one_job() {
  local response
  response="$(new_jit_runner)" || { echo "could not create a JIT runner; retry in ${RETRY_SECONDS}s"; return 1; }
  runner_id="$(jq -r '.runner.id' <<< "$response")"
  echo "$(date '+%H:%M:%S') runner $runner_id waiting for a job (label $LABEL)"
  if hand_to_vm <<< "$response" && vm sudo systemctl start --wait retail-runner.service </dev/null; then
    runner_id=""                                  # used: GitHub removes an ephemeral runner after its job
  else
    delete_unused_runner
    return 1
  fi
}

trap stop INT TERM

limactl list --quiet | grep -qx "$VM" || { echo "VM $VM not found; create it: .github/scripts/runner-vm/create-vm.sh" >&2; exit 1; }
limactl start --tty=false "$VM" >/dev/null 2>&1 || true
while true; do
  serve_one_job || sleep "$RETRY_SECONDS"
done
