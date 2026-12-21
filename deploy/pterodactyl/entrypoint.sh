#!/usr/bin/env bash
set -euo pipefail

cd /home/container

if [[ ! -f ptero_launcher.py ]]; then
    echo '[Randopolis] Pterodactyl launcher is missing. Install the server with the Randopolis WebHost egg.' >&2
    exit 1
fi
if [[ -L WebHost.py || -L .randopolis-revision || -L ptero_launcher.py ]]; then
    echo '[Randopolis] Unexpected symbolic link for the server entrypoint or version file.' >&2
    exit 1
fi

if [[ ! -f WebHost.py ]]; then
    echo '[Randopolis] Copying application files into the persistent server directory.'
    python3 /opt/pterodactyl/sync_application.py
elif [[ ! -f .randopolis-revision ]]; then
    echo '[Randopolis] Existing application has no Randopolis revision marker; refusing to replace it.' >&2
    exit 1
elif ! cmp -s /app/.randopolis-revision .randopolis-revision; then
    installed_revision="$(cat .randopolis-revision)"
    migration_revision="$(cat /opt/pterodactyl/migration-base-revision)"
    if [[ -z "$migration_revision" || "$installed_revision" != "$migration_revision" ]]; then
        echo "[Randopolis] Unsupported application revision; refusing to replace it." >&2
        exit 1
    fi
    echo '[Randopolis] Updating application files; preserving configuration and server data.'
    python3 /opt/pterodactyl/sync_application.py
fi

exec /bin/bash -c "exec ${STARTUP:-python3 ptero_launcher.py}"
