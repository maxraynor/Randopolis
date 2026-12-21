#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
test_dir="$repo_root/test/distribution/pterodactyl"
output_ref="${1:-randopolis-ci:local}"
base_release_url="https://github.com/maxraynor/Randopolis/releases/download/V1.0.0/Randopolis-WebHost-V1.0.0-pterodactyl-linux-amd64.tar.gz"
base_release_sha="46b2966ee4cb5e3a2dfa66da8e1c961dfa13aeb0a8de8323501a8e441472ef3c"
run_id="$(date +%s)-$$-${RANDOM}"
source_ref="randopolis-ci-source:${run_id}"
candidate_ref="randopolis-ci-candidate:${run_id}"
volume_name="randopolis-ptero-qa-${run_id}"
baseline_container="randopolis-ptero-v1-${run_id}"
candidate_container="randopolis-ptero-current-${run_id}"
fresh_container="randopolis-ptero-fresh-${run_id}"
tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/randopolis-ptero-verify.XXXXXX")"
loaded_refs=()
test_volumes=()
test_containers=()
test_images=()
fresh_volume="randopolis-ptero-fresh-${run_id}"

cleanup() {
    for container in "${test_containers[@]}"; do docker rm -f "$container" >/dev/null 2>&1 || true; done
    for volume in "${test_volumes[@]}"; do docker volume rm "$volume" >/dev/null 2>&1 || true; done
    for ref in "${test_images[@]}"; do docker image rm "$ref" >/dev/null 2>&1 || true; done
    if ((${#loaded_refs[@]})); then
        docker image rm "${loaded_refs[@]}" >/dev/null 2>&1 || true
    fi
    rm -rf -- "$tmp_dir"
}
trap cleanup EXIT

fail() { echo "[pterodactyl-verify] $*" >&2; exit 1; }
command -v docker >/dev/null || fail 'Docker CLI is required.'
command -v curl >/dev/null || fail 'curl is required.'
command -v python3 >/dev/null || fail 'Python 3 is required.'
[[ "$(uname -s)" == Linux ]] || fail 'This check requires a Linux Docker host (host networking is used for room ports).'
docker info >/dev/null || fail 'Docker daemon is unavailable.'
docker image inspect "$output_ref" >/dev/null 2>&1 && fail "Output image already exists: $output_ref (choose a unique tag)."
for ref in "$source_ref" "$candidate_ref"; do
    docker image inspect "$ref" >/dev/null 2>&1 && fail "Temporary image tag already exists: $ref"
done
for name in "$baseline_container" "$candidate_container" "$fresh_container"; do
    docker container inspect "$name" >/dev/null 2>&1 && fail "Temporary container name already exists: $name"
done
for volume in "$volume_name" "$fresh_volume"; do
    docker volume inspect "$volume" >/dev/null 2>&1 && fail "Temporary volume already exists: $volume"
done

upgrade_base=""
baseline_revision=""
if [[ "${PTERODACTYL_UPGRADE_FROM_V1:-0}" == 1 ]]; then
    [[ "${GITHUB_ACTIONS:-}" == true && "${RANDOPOLIS_RUNNER_ENVIRONMENT:-}" == github-hosted \
        && "${RUNNER_OS:-}" == Linux && "${RUNNER_ARCH:-}" == X64 ]] \
        || fail 'V1 baseline download is restricted to the GitHub-hosted Linux x64 runner.'
    archive="$tmp_dir/randopolis-v1-pterodactyl.tar.gz"
    echo '[pterodactyl-verify] Downloading the SHA-pinned V1.0.0 baseline from GitHub Releases.'
    curl --fail --location --retry 3 --silent --show-error "$base_release_url" --output "$archive"
    printf '%s  %s\n' "$base_release_sha" "$archive" | sha256sum --check --status \
        || fail 'V1.0.0 release archive SHA-256 does not match the reviewed value.'
    mapfile -t proposed_refs < <(python3 - "$archive" <<'PY'
import json, sys, tarfile
with tarfile.open(sys.argv[1], "r:gz") as archive:
    manifest = json.load(archive.extractfile("manifest.json"))
refs = [ref for image in manifest for ref in (image.get("RepoTags") or [])]
if not refs:
    raise SystemExit("Release archive contains no Docker image tags")
print("\n".join(refs))
PY
    )
    ((${#proposed_refs[@]})) || fail 'Could not read the V1 image tags from the release archive.'
    for ref in "${proposed_refs[@]}"; do
        docker image inspect "$ref" >/dev/null 2>&1 && fail "Refusing to overwrite pre-existing image tag: $ref"
    done
    docker load --input "$archive" >/dev/null
    loaded_refs=("${proposed_refs[@]}")
    upgrade_base="${loaded_refs[0]}"
    [[ "$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$upgrade_base")" == linux/amd64 ]] \
        || fail "V1 baseline is not linux/amd64: $upgrade_base"
    [[ "$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.title"}}' "$upgrade_base")" == 'Randopolis WebHost for Pterodactyl' ]] \
        || fail "Loaded V1 image does not have the expected Randopolis Pterodactyl label: $upgrade_base"
    baseline_revision="$(docker run --rm --network none --entrypoint cat "$upgrade_base" /app/.randopolis-revision)" \
        || fail 'V1 baseline does not contain its Randopolis application revision marker.'
    [[ -n "$baseline_revision" ]] || fail 'V1 baseline revision marker is empty.'
    [[ "$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.version"}}' "$upgrade_base")" == "$baseline_revision" ]] \
        || fail 'V1 baseline image version label does not match its application revision marker.'
fi

current_revision="$(git -C "$repo_root" rev-parse HEAD)"
echo "[pterodactyl-verify] Building current source as linux/amd64 ($current_revision)."
docker build --platform linux/amd64 --tag "$source_ref" --file "$repo_root/Dockerfile" "$repo_root"
test_images+=("$source_ref")
docker build --platform linux/amd64 \
    --build-arg "RANDOPOLIS_BASE=$source_ref" \
    --build-arg "REVISION=$current_revision" \
    --build-arg "MIGRATION_BASE_REVISION=$baseline_revision" \
    --tag "$candidate_ref" \
    --file "$repo_root/deploy/pterodactyl/Dockerfile" "$repo_root"

test_images+=("$candidate_ref")

# An unknown server tree must be left alone. Exercise the real entrypoint without a
# persistent volume or network, and use a harmless startup command if a guard regresses.
docker run --rm -i --network none --user 1000:1000 --env STARTUP=true \
    --entrypoint /bin/bash "$candidate_ref" -eu -s <<'SH'
touch ptero_launcher.py
echo original > WebHost.py
echo original > ap.db3
for mode in missing unknown; do
    if [[ "$mode" == unknown ]]; then echo unsupported > .randopolis-revision; fi
    if /opt/pterodactyl/entrypoint.sh; then
        echo "Unexpected startup with $mode revision" >&2
        exit 1
    fi
    [[ "$(cat WebHost.py)" == original && "$(cat ap.db3)" == original ]]
    if [[ "$mode" == missing ]]; then
        [[ ! -e .randopolis-revision ]]
    else
        [[ "$(cat .randopolis-revision)" == unsupported ]]
    fi
done
echo "Unmarked and unknown server revisions were preserved."
SH

http_port="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1]); s.close()')"
room_port="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1]); s.close()')"
while [[ "$http_port" == "$room_port" ]]; do
    room_port="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1]); s.close()')"
done
docker volume create "$volume_name" >/dev/null
test_volumes=("$volume_name")

prepare_volume() {
    docker run --rm --network none --user 1000:1000 \
        --mount "type=volume,source=$volume_name,target=/home/container" \
        --mount "type=bind,source=$test_dir,target=/qa,readonly" \
        --entrypoint python3 "$candidate_ref" /qa/prepare_fixture.py "$http_port" "$room_port"
}

run_service() {
    local ref="$1" name="$2"
    docker run --detach --name "$name" --network host --user 1000:1000 \
        --env "PORT=$http_port" --env 'STARTUP=python3 ptero_launcher.py' \
        --mount "type=volume,source=$volume_name,target=/home/container" \
        --mount "type=bind,source=$test_dir,target=/qa,readonly" \
        "$ref" >/dev/null
    test_containers+=("$name")
}

wait_http() {
    local name="$1" attempt
    for ((attempt=1; attempt<=90; attempt++)); do
        if curl --fail --silent --max-time 5 "http://127.0.0.1:$http_port/" >/dev/null; then
            echo "[pterodactyl-verify] $name serves HTTP."
            return
        fi
        if [[ "$(docker inspect --format '{{.State.Status}}' "$name" 2>/dev/null || true)" != running ]]; then
            docker logs "$name" >&2 || true
            fail "$name exited during startup."
        fi
        sleep 1
    done
    docker logs "$name" >&2 || true
    fail "$name did not become ready."
}

wait_healthy() {
    local name="$1" attempt status
    for ((attempt=1; attempt<=100; attempt++)); do
        status="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$name")"
        [[ "$status" == healthy ]] && return
        [[ "$status" != none && "$status" != unhealthy ]] || fail "$name health check is '$status'."
        sleep 1
    done
    fail "$name did not become healthy (last state: $status)."
}

verify_nonroot() {
    local name="$1"
    [[ "$(docker exec "$name" id -u)" == 1000 ]] || fail "$name is not running as UID 1000."
}

if [[ -n "$upgrade_base" ]]; then
    prepare_volume
    run_service "$upgrade_base" "$baseline_container"
    wait_http "$baseline_container"
    verify_nonroot "$baseline_container"
    docker exec "$baseline_container" python3 /qa/exercise.py seed "$http_port" "$room_port"
    docker stop --time 30 "$baseline_container" >/dev/null
    docker rm "$baseline_container" >/dev/null
    docker run --rm --network none --user 1000:1000 \
        --mount "type=volume,source=$volume_name,target=/home/container" \
        --mount "type=bind,source=$test_dir,target=/qa,readonly" \
        --entrypoint python3 "$candidate_ref" /qa/exercise.py preflight "$http_port" "$room_port"
    echo '[pterodactyl-verify] V1 room database is stopped cleanly; starting the current image on the same volume.'
else
    prepare_volume
fi

run_service "$candidate_ref" "$candidate_container"
wait_http "$candidate_container"
verify_nonroot "$candidate_container"

if [[ -n "$upgrade_base" ]]; then
    [[ "$(docker exec "$candidate_container" cat .randopolis-revision)" == "$current_revision" ]] \
        || fail 'Application revision marker was not updated in the persistent volume.'
    docker exec "$candidate_container" python3 /qa/exercise.py verify "$http_port" "$room_port"
else
    docker exec "$candidate_container" python3 /qa/exercise.py seed "$http_port" "$room_port"
fi
docker restart --time 30 "$candidate_container" >/dev/null
wait_http "$candidate_container"
docker exec "$candidate_container" python3 /qa/exercise.py verify "$http_port" "$room_port"

health_status="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$candidate_container")"
[[ "$health_status" == healthy ]] || wait_healthy "$candidate_container"

if [[ -n "$upgrade_base" ]]; then
    docker rm -f "$candidate_container" >/dev/null
    docker volume rm "$volume_name" >/dev/null
    volume_name="$fresh_volume"
    docker volume create "$volume_name" >/dev/null
    test_volumes+=("$volume_name")
    prepare_volume
    run_service "$candidate_ref" "$fresh_container"
    wait_http "$fresh_container"
    verify_nonroot "$fresh_container"
    docker exec "$fresh_container" python3 /qa/exercise.py seed "$http_port" "$room_port"
    docker restart --time 30 "$fresh_container" >/dev/null
    wait_http "$fresh_container"
    docker exec "$fresh_container" python3 /qa/exercise.py verify "$http_port" "$room_port"
    wait_healthy "$fresh_container"
fi

docker image inspect "$output_ref" >/dev/null 2>&1 && fail "Output image appeared during verification: $output_ref"
docker tag "$candidate_ref" "$output_ref"
echo "[pterodactyl-verify] Verified image is available as $output_ref (linux/amd64)."
