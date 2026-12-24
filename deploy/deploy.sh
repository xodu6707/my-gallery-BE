#!/usr/bin/env bash
set -euo pipefail
umask 077
cd /opt/gallery
exec 9>deploy.lock
flock -w 720 9
pattern='^[a-f0-9]{40}-([1-9][0-9]{0,14})-([1-9][0-9]{0,6})$'
[[ $2 =~ $pattern ]] || exit 2
run=${BASH_REMATCH[1]}
attempt=${BASH_REMATCH[2]}
if [[ ! -s release.tags ]]; then
  echo "Missing release.tags. Seed the backend and frontend tags first (docs/AWS.md)." >&2
  exit 4
fi
read -r backend frontend < release.tags || [[ -n $frontend ]]
[[ $backend =~ $pattern && $frontend =~ $pattern ]] || exit 2
old_backend=$backend
old_frontend=$frontend
case "$1" in
  backend) previous=$backend; backend=$2 ;;
  frontend) previous=$frontend; frontend=$2 ;;
  *) exit 2 ;;
esac
[[ $previous =~ $pattern ]]
if (( run < BASH_REMATCH[1] || (run == BASH_REMATCH[1] && attempt < BASH_REMATCH[2]) )); then
  echo "Refusing stale deployment" >&2
  exit 3
fi

export AWS_REGION=ap-northeast-2
registry="$(aws sts get-caller-identity --query Account --output text).dkr.ecr.$AWS_REGION.amazonaws.com"
export DOCKER_CONFIG
DOCKER_CONFIG=$(mktemp -d)
trap 'rm -f "$DOCKER_CONFIG/config.json"; rmdir "$DOCKER_CONFIG" || true' EXIT
aws ecr get-login-password | docker login --username AWS --password-stdin "$registry"

images() {
  export API_IMAGE="$registry/gallery-api:$1"
  export INGEST_IMAGE="$registry/gallery-ingest:$1"
  export WEB_IMAGE="$registry/gallery-web:$2"
}
compose() {
  docker compose --env-file /etc/gallery/runtime.env -f compose.aws.yaml "$@"
}
activate() {
  # Refresh Nginx DNS when the API container changes.
  compose up -d --no-build --pull never --force-recreate "${services[@]}" || return 1
  for i in {1..30}; do
    if curl -fsS --max-time 3 http://127.0.0.1:15173/login | grep -q 'id="root"' &&
       curl -fsS --max-time 3 http://127.0.0.1:15173/api/stack | jq -e '.database == "UP" and .status == "UP"' >/dev/null &&
       compose exec -T ingest node -e 'fetch("http://127.0.0.1:8090/health",{signal:AbortSignal.timeout(3000)}).then(r=>process.exit(r.ok?0:1))'; then
      return 0
    fi
    sleep 3
  done
  return 1
}
services=(ingest api web)
if [[ $1 == frontend && -f initialized ]]; then
  services=(--no-deps web)
fi
images "$backend" "$frontend"
compose config --quiet
compose pull
printf '%s %s\n' "$backend" "$frontend" > release.next
if activate && mv release.next release.tags; then
  touch initialized
  exit 0
fi
echo "Deployment failed" >&2
if [[ -f initialized ]]; then
  images "$old_backend" "$old_frontend"
  if activate; then
    echo "Restored previous images" >&2
  else
    echo "Rollback failed, inspect EC2 immediately" >&2
  fi
else
  compose stop
fi
exit 1
