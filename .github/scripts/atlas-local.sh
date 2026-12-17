#!/usr/bin/env bash
# Throwaway local Atlas (mongodb-atlas-local) for the tests that need $vectorSearch, Search and change streams.
#   .github/scripts/atlas-local.sh start   start it on a free port of 127.0.0.1, wait until healthy, export LOCAL_ATLAS_URI
#   .github/scripts/atlas-local.sh stop    remove it and its volumes (always run it, even after a failure)
# Works on the Mac runner (Colima or Docker Desktop) and on any Linux Docker, unlike `services:`, which is Linux only.
# The port is chosen by Docker, so two runs on the same machine never collide on 27017.
set -euo pipefail

IMAGE="${ATLAS_LOCAL_IMAGE:-mongodb/mongodb-atlas-local:9}"
NAME="retail-ci-atlas-${GITHUB_RUN_ID:-local}-${GITHUB_RUN_ATTEMPT:-0}-${GITHUB_JOB:-job}"
LABEL="com.myonlineretail.ci=atlas-local"
HEALTHY_WITHIN_SECONDS=180

export_uri() {
  local port uri
  port="$(docker port "$NAME" 27017/tcp | head -1 | awk -F: '{print $NF}')"
  uri="mongodb://127.0.0.1:${port}/?directConnection=true"
  if [[ -n "${GITHUB_ENV:-}" ]]; then
    echo "LOCAL_ATLAS_URI=$uri" >> "$GITHUB_ENV"
  fi
  echo "local Atlas ready: $uri"
}

wait_healthy() {
  local waited=0 status
  until status="$(docker inspect --format '{{.State.Health.Status}}' "$NAME")" && [[ "$status" == healthy ]]; do
    if (( waited >= HEALTHY_WITHIN_SECONDS )); then
      echo "local Atlas not healthy after ${HEALTHY_WITHIN_SECONDS}s (status: ${status:-unknown}); last logs:" >&2
      docker logs --tail 40 "$NAME" >&2 || true
      return 1
    fi
    sleep 2
    waited=$((waited + 2))
  done
}

start() {
  stop >/dev/null 2>&1 || true   # a rerun of the same job reuses the name
  docker run --detach --name "$NAME" --label "$LABEL" \
    --publish 127.0.0.1::27017 \
    --health-interval 2s --health-start-period 60s \
    "$IMAGE" >/dev/null
  wait_healthy
  export_uri
}

stop() {
  docker rm --force --volumes "$NAME" >/dev/null 2>&1 || true
  echo "local Atlas removed: $NAME"
}

case "${1:-}" in
  start) start ;;
  stop) stop ;;
  *) echo "usage: $0 start|stop" >&2; exit 2 ;;
esac
