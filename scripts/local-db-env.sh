#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
icms_env_path=${1:-.env}
umask 077
set -o noclobber
python3 - <<'PY' > "$icms_env_path"
from secrets import token_urlsafe

for role in ("ADMIN", "MIGRATOR", "APP"):
    print(f"ICMS_DB_{role}_PASSWORD={token_urlsafe(32)}")
PY
printf 'Wrote local PostgreSQL settings to %s\n' "$icms_env_path"
