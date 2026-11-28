#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
icms_test_dir=$(mktemp -d)
icms_test_python=${ICMS_PYTHON:-.venv/bin/python}
icms_test_api_port=${ICMS_BROWSER_API_PORT:-8040}
icms_test_web_port=${ICMS_BROWSER_WEB_PORT:-3040}
icms_test_api_pid=
icms_test_web_pid=
cleanup() {
  if [[ -n $icms_test_web_pid ]]; then kill "$icms_test_web_pid" 2>/dev/null || true; fi
  if [[ -n $icms_test_api_pid ]]; then kill "$icms_test_api_pid" 2>/dev/null || true; fi
  rm -rf "$icms_test_dir"
}
trap cleanup EXIT

export DATABASE_URL="sqlite:///$icms_test_dir/browser.db"
export ICMS_AUTH_MODE=local
export ICMS_BROWSER_BASE_URL="http://127.0.0.1:$icms_test_web_port"
export ICMS_PUBLIC_ORIGIN="$ICMS_BROWSER_BASE_URL"
export ICMS_BROWSER_CREDENTIALS="$icms_test_dir/accounts.json"
export ICMS_DEV_API_TARGET="http://127.0.0.1:$icms_test_api_port"

"$icms_test_python" -m alembic upgrade head
"$icms_test_python" -m backend.app.demo --credentials-file "$ICMS_BROWSER_CREDENTIALS"
"$icms_test_python" -m uvicorn backend.app.main:app --host 127.0.0.1 --port "$icms_test_api_port" \
  >"$icms_test_dir/api.log" 2>&1 &
icms_test_api_pid=$!
(cd frontend && exec ./node_modules/.bin/vite preview --host 127.0.0.1 --port "$icms_test_web_port" --strictPort) \
  >"$icms_test_dir/web.log" 2>&1 &
icms_test_web_pid=$!
for ((attempt = 0; attempt < 80; ++attempt)); do
  if curl -fsS "$ICMS_BROWSER_BASE_URL/api/v1/auth/config" > /dev/null 2>&1; then
    cd frontend
    npm run test:e2e "$@"
    exit
  fi
  if ! kill -0 "$icms_test_web_pid" 2>/dev/null || ! kill -0 "$icms_test_api_pid" 2>/dev/null; then break; fi
  sleep .2
done
cat "$icms_test_dir/api.log" "$icms_test_dir/web.log" >&2
exit 1
