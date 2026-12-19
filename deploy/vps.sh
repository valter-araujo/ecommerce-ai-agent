#!/usr/bin/env bash
# Publish the demo on the VPS. Runs on the Mac, from the repository folder; talks to the VPS over SSH.
#   deploy/vps.sh check            read-only look at the server: user, containers, ports, networks, volumes
#   deploy/vps.sh secrets          copy .env and the API secrets (owner uid 1000, mode 400); values never printed
#   deploy/vps.sh release          ship the committed HEAD, build images tagged with its short commit, start
#   deploy/vps.sh rollback <tag>   start an earlier tag again (images stay on the server), no build
#   deploy/vps.sh restart-api      recreate only the api container (reads the secret files again), same tag
#   deploy/vps.sh status           containers of this project, certificate, /api/health
# Conventions (names, tags, labels): docs/deploy-vps.md.
set -euo pipefail

# The VPS address and the public domain have no default: they come from the shell or from the local .env.
setting() {   # setting NAME: value from the environment, else the NAME=value line of .env
  local value="${!1:-}"
  if [ -z "$value" ] && [ -f .env ]; then
    value=$(sed -n "s/^$1=//p" .env | tail -n 1 | tr -d '"'"'"'\r')
  fi
  [ -n "$value" ] || { echo "missing $1: add $1=... to .env (example in .env.example)" >&2; exit 1; }
  printf '%s' "$value"
}
VPS_SSH=$(setting VPS_SSH)              # user@host of the VPS, e.g. deploy@203.0.113.10
DOMAIN=$(setting PUBLIC_HOST)           # public domain with the HTTPS certificate, e.g. vps.example.com
VPS_KEY="${VPS_KEY:-$HOME/.ssh/retail_demo_vps}"
REMOTE_DIR="retail-copilot"            # ~/retail-copilot on the VPS; the Compose project has the same name
# Source folders emptied before each release, so a file deleted from git is deleted on the VPS too (a stale one breaks the build).
SOURCE_DIRS="frontend/src frontend/scripts backend/copilot backend/scripts backend/tests"
PROJECT_LABEL="com.myonlineretail.project=retail-copilot"
API_SECRETS=(mongodb_copilot_app_password mongodb_retail_ro_password mongodb_checkout_app_password mongodb_demo_reset_password openai_api_key access_code_agent access_code_customer)
OPTIONAL_SECRETS=(meta_app_secret meta_whatsapp_token meta_webhook_verify_token voyage_api_key)   # WhatsApp (Meta), Voyage AI: copied when present; off without them
METRICS_SECRETS=(mongodb_metrics_ro_password grafana_cloud_metrics_token)   # collector only (DIF-02); optional
APP_UID=1000                            # appuser inside the api image

SSH=(ssh -i "$VPS_KEY" -o IdentitiesOnly=yes "$VPS_SSH")
SCP=(scp -q -i "$VPS_KEY" -o IdentitiesOnly=yes)

# Compose files on the VPS, read there: WhatsApp and Voyage files only when their secret is on the server.
REMOTE_FILES='-f docker-compose.yml -f docker-compose.vps.yml $(test -f secrets/meta_whatsapp_token && echo -f docker-compose.whatsapp.yml) $(test -f secrets/voyage_api_key && echo -f docker-compose.voyage.yml)'
# Compose on the VPS, always with the tag in ~/retail-copilot/RELEASE, so a plain restart never picks another image.
REMOTE_COMPOSE='cd ~/'"$REMOTE_DIR"' && APP_VERSION=$(cat RELEASE) APP_ENV=vps docker compose '"$REMOTE_FILES"

check() {
  "${SSH[@]}" bash -s <<'EOF'
echo "== user";       id
echo "== containers"; docker ps -a --format '{{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'
echo "== listening";  sudo ss -tlnp | awk 'NR==1 || /LISTEN/' | awk '{print $4, $6}'
echo "== networks";   docker network ls --format '{{.Name}}'
echo "== volumes";    docker volume ls --format '{{.Name}}'
echo "== images";     docker images --format '{{.Repository}}:{{.Tag}}'
echo "== folder";     ls -la ~ | awk 'NR>1 {print $1, $3, $NF}'
EOF
}

secrets() {
  local file
  for file in "${API_SECRETS[@]}"; do
    test -s "secrets/$file" || { echo "missing secrets/$file (make secret NAME=$file or make access-codes)"; exit 1; }
  done
  test -f .env || { echo "missing .env"; exit 1; }
  local names=("${API_SECRETS[@]}") profiles=""
  for file in "${OPTIONAL_SECRETS[@]}"; do
    if test -s "secrets/$file"; then names+=("$file"); else echo "skipping secrets/$file (optional; make secret NAME=$file)"; fi
  done
  if metrics_ready; then
    names+=("${METRICS_SECRETS[@]}") profiles="metrics"
  else
    echo "metrics collector off: needs secrets/${METRICS_SECRETS[*]} and GRAFANA_CLOUD_METRICS_URL/USER in .env"
  fi
  local upload
  upload=$("${SSH[@]}" "mkdir -p ~/$REMOTE_DIR && mktemp -d")
  "${SCP[@]}" .env "${names[@]/#/secrets/}" "$VPS_SSH:$upload/"
  "${SSH[@]}" bash -s -- "$upload" "$REMOTE_DIR" "$DOMAIN" "$APP_UID" "$profiles" "${names[@]}" <<'EOF'
set -euo pipefail
upload=$1 dir=$2 domain=$3 uid=$4 profiles=$5; shift 5
cd ~/"$dir"
# .env: the Mac's settings, with the public address of the VPS and the Compose profiles (metrics or none).
grep -v -E '^(PUBLIC_URL|PUBLIC_HOST|COMPOSE_PROFILES|VPS_SSH)=' "$upload/.env" > .env
printf 'PUBLIC_HOST=%s\nPUBLIC_URL=https://%s\nCOMPOSE_PROFILES=%s\n' "$domain" "$domain" "$profiles" >> .env
chmod 600 .env
sudo mkdir -p secrets
for name in "$@"; do sudo install -o "$uid" -g "$uid" -m 400 "$upload/$name" "secrets/$name"; done
sudo chown "$uid:$uid" secrets && sudo chmod 700 secrets   # only uid 1000 lists or reads it; Docker (root) still mounts the files
rm -rf "$upload"
sudo ls -l secrets | awk 'NR>1 {print $1, $3, $NF}'
EOF
}

# The collector starts only when its two secrets and the Grafana Cloud address are on the Mac.
metrics_ready() {
  local file
  for file in "${METRICS_SECRETS[@]}"; do test -s "secrets/$file" || return 1; done
  grep -q -E '^GRAFANA_CLOUD_METRICS_URL=https://' .env && grep -q -E '^GRAFANA_CLOUD_METRICS_USER=[0-9]+$' .env
}

release() {
  test -z "$(git status --porcelain)" || { echo "uncommitted changes: commit or stash first"; exit 1; }
  local version
  version=$(git rev-parse --short=7 HEAD)
  git archive --format=tar HEAD -- . ':(exclude)secrets' | "${SSH[@]}" "mkdir -p ~/$REMOTE_DIR && cd ~/$REMOTE_DIR && rm -rf $SOURCE_DIRS && tar -x"
  "${SSH[@]}" bash -s -- "$REMOTE_DIR" "$version" <<'EOF'
set -euo pipefail
dir=$1 version=$2
cd ~/"$dir"
test -f RELEASE && cp RELEASE RELEASE.previous
echo "$version" > RELEASE
files=(-f docker-compose.yml -f docker-compose.vps.yml)
test -f secrets/meta_whatsapp_token && files+=(-f docker-compose.whatsapp.yml)   # WhatsApp channel only with its token
test -f secrets/voyage_api_key && files+=(-f docker-compose.voyage.yml)          # semantic memory recall only with its key
compose() { APP_VERSION="$version" APP_ENV=vps docker compose "${files[@]}" "$@"; }
compose build
for service in api web; do docker tag "retail-copilot/$service:$version" "retail-copilot/$service:latest"; done
compose up -d
echo "$(date -u +%FT%TZ) $version" >> RELEASES.log
EOF
  echo "released $version"
}

rollback() {
  local version=${1:?usage: deploy/vps.sh rollback <tag> (tags: docker images retail-copilot/api on the VPS)}
  "${SSH[@]}" "cd ~/$REMOTE_DIR && docker image inspect retail-copilot/api:$version retail-copilot/web:$version >/dev/null \
    && cp RELEASE RELEASE.previous && echo $version > RELEASE && $REMOTE_COMPOSE up -d --no-build \
    && echo \"\$(date -u +%FT%TZ) $version rollback\" >> RELEASES.log"
  echo "running $version"
}

restart_api() {
  "${SSH[@]}" "$REMOTE_COMPOSE up -d --force-recreate --no-build api"
}

status() {
  "${SSH[@]}" "docker ps --filter label=$PROJECT_LABEL --format '{{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'"
  echo "== https://$DOMAIN"
  curl -sS -o /dev/null -w 'HTTP %{http_code}, certificate verified: %{ssl_verify_result} (0 = ok)\n' "https://$DOMAIN/"
  curl -sS "https://$DOMAIN/api/health"; echo
}

case "${1:-}" in
  check | secrets | release | status) "$1" ;;
  restart-api) restart_api ;;
  rollback) rollback "${2:-}" ;;
  *) sed -n '2,8p' "$0"; exit 1 ;;
esac
