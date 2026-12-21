ARG RANDOPOLIS_BASE=randopolis-ci-source:local
FROM ${RANDOPOLIS_BASE}

ARG REVISION=unknown
ARG MIGRATION_BASE_REVISION=
LABEL org.opencontainers.image.title="Randopolis WebHost for Pterodactyl" \
      org.opencontainers.image.source="https://github.com/maxraynor/Randopolis" \
      org.opencontainers.image.revision="${REVISION}"

USER root
RUN set -eu; \
    mkdir -p /home/container /opt/pterodactyl; \
    chown 1000:1000 /home/container; \
    printf '%s\n' "$REVISION" > /app/.randopolis-revision; \
    printf '%s\n' "$MIGRATION_BASE_REVISION" > /opt/pterodactyl/migration-base-revision; \
    find /app -type f -printf '%P\n' | sort > /opt/pterodactyl/app-files.txt; \
    chmod 0444 /opt/pterodactyl/app-files.txt /opt/pterodactyl/migration-base-revision

COPY deploy/pterodactyl/entrypoint.sh deploy/pterodactyl/sync_application.py /opt/pterodactyl/
RUN chmod 0555 /opt/pterodactyl/entrypoint.sh

ENV USER=container \
    HOME=/home/container \
    SKIP_REQUIREMENTS_UPDATE=true \
    PYTHONUNBUFFERED=1
WORKDIR /home/container
USER 1000:1000

STOPSIGNAL SIGINT
ENTRYPOINT ["/bin/bash", "/opt/pterodactyl/entrypoint.sh"]
