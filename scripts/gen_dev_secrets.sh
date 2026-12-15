#!/usr/bin/env bash
# Writes random local development secrets into ./secrets/ (gitignored, never committed).
# Existing files are kept, so a running database keeps working; delete a file to rotate it.
# The files are mode 644 inside a 700 directory: the containers run as uid 10001 / mysql, which
# are not the host user, and compose bind-mounts each file with its host permissions.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
umask 077
mkdir -p secrets
chmod 700 secrets

for name in db_root_password db_api_password db_planner_password db_rtcore_password \
    db_migrate_password redis_password; do
    file="secrets/${name}"
    if [ -s "$file" ]; then
        echo "keep    ${file}"
        continue
    fi
    # 48 hex chars: matches the init script's [A-Za-z0-9._-]{24,128} and needs no URL escaping.
    python3 -c 'import secrets; print(secrets.token_hex(24))' > "$file"
    chmod 644 "$file"
    echo "created ${file}"
done
