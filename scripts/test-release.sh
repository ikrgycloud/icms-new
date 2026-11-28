#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077

export ICMS_RELEASE_IMAGE=${1:?Usage: scripts/test-release.sh repository:tag}
export ICMS_SMOKE_DIR
ICMS_SMOKE_DIR=$(mktemp -d)
export ICMS_RUNTIME_ENV_FILE="$ICMS_SMOKE_DIR/runtime.env"
export ICMS_MIGRATION_ENV_FILE="$ICMS_SMOKE_DIR/migration.env"
export ICMS_DEPLOYMENT_TIER=staging ICMS_RELEASE_PORT=8012
compose=(docker compose -p "icms-smoke-$$" -f compose.release.yml -f infrastructure/smoke/compose.yml)
started=false
cleanup() {
  local status=$?
  if [[ $started == true ]]; then
    if [[ $status != 0 ]]; then "${compose[@]}" logs --tail=80 >&2 || true; fi
    "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  fi
  rm -rf "$ICMS_SMOKE_DIR"
}
trap cleanup EXIT

openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj '/CN=ICMS smoke CA' \
  -keyout "$ICMS_SMOKE_DIR/ca.key" -out "$ICMS_SMOKE_DIR/ca.crt" 2>/dev/null
openssl req -new -newkey rsa:2048 -nodes -subj '/CN=app.icms.test' \
  -keyout "$ICMS_SMOKE_DIR/server.key" -out "$ICMS_SMOKE_DIR/server.csr" 2>/dev/null
cat > "$ICMS_SMOKE_DIR/leaf.ext" <<'CONFIG'
subjectAltName=DNS:app.icms.test,DNS:idp.icms.test,DNS:database
extendedKeyUsage=serverAuth
CONFIG
openssl x509 -req -days 2 -in "$ICMS_SMOKE_DIR/server.csr" -CA "$ICMS_SMOKE_DIR/ca.crt" \
  -CAkey "$ICMS_SMOKE_DIR/ca.key" -CAcreateserial -extfile "$ICMS_SMOKE_DIR/leaf.ext" \
  -out "$ICMS_SMOKE_DIR/server.crt" 2>/dev/null
cat > "$ICMS_SMOKE_DIR/nginx.conf" <<'CONFIG'
server {
  listen 3453 ssl;
  access_log off;
  ssl_certificate /fixture/server.crt;
  ssl_certificate_key /fixture/server.key;
  location / {
    proxy_set_header Host $http_host;
    proxy_pass http://app:8010;
  }
}
CONFIG
python3 infrastructure/smoke/generate.py "$ICMS_SMOKE_DIR"
# The fixture directory is private on the host. Only these disposable inputs are mounted into services.
chmod 644 "$ICMS_SMOKE_DIR/"{ca.crt,server.crt,server.key,realm.json,nginx.conf}
started=true
"${compose[@]}" up -d --build --wait database identity
"${compose[@]}" run --rm migrate
"${compose[@]}" run --rm --no-deps app python -m backend.app.cli preflight
migration_url=$(sed -n 's/^DATABASE_URL=//p' "$ICMS_MIGRATION_ENV_FILE")
if DATABASE_URL="$migration_url" "${compose[@]}" run --rm --no-deps -e DATABASE_URL app python -m backend.app.cli preflight; then
  printf 'The application preflight unexpectedly accepted the migration database role.\n' >&2
  exit 1
fi
subject=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["subject"])' "$ICMS_SMOKE_DIR/account.json")
"${compose[@]}" run --rm --no-deps app python -m backend.app.cli bootstrap --oidc-subject "$subject"
"${compose[@]}" up -d --wait app edge

tls_curl=(curl --noproxy '*' --cacert "$ICMS_SMOKE_DIR/ca.crt" --max-time 4)
app_url=https://app.icms.test:3453
issuer_url=https://idp.icms.test:3553
for _ in {1..100}; do
  if "${tls_curl[@]}" --resolve idp.icms.test:3553:127.0.0.1 -fsS \
    "$issuer_url/realms/icms-smoke/.well-known/openid-configuration" >/dev/null 2>&1; then break; fi
  sleep 1
done
"${tls_curl[@]}" --resolve idp.icms.test:3553:127.0.0.1 -fsS   "$issuer_url/realms/icms-smoke/.well-known/openid-configuration" >/dev/null
"${tls_curl[@]}" --resolve app.icms.test:3453:127.0.0.1 -fsS "$app_url/readyz"
export ICMS_SMOKE_ACCOUNT="$ICMS_SMOKE_DIR/account.json"
ICMS_SMOKE_TLS_PIN=$(openssl x509 -in "$ICMS_SMOKE_DIR/server.crt" -pubkey -noout |
  openssl pkey -pubin -outform DER | openssl dgst -sha256 -binary | openssl base64 -A)
export ICMS_SMOKE_TLS_PIN
node frontend/tests/release-smoke.mjs

"${compose[@]}" exec -T database pg_dump --format=custom -U postgres icms > "$ICMS_SMOKE_DIR/recovery.dump"
"${compose[@]}" exec -T database createdb -U postgres --owner=icms_migrator icms_recovery
"${compose[@]}" exec -T database pg_restore --exit-on-error -U postgres -d icms_recovery < "$ICMS_SMOKE_DIR/recovery.dump"
restored=$("${compose[@]}" exec -T database psql -U postgres -d icms_recovery -Atc \
  "SELECT count(*) FROM education_groups WHERE name = 'Release verification group'")
[[ "$restored" == 1 ]]
printf 'Restored the release fixture and verified the group written through the browser.\n'
