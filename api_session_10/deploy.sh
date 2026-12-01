#!/usr/bin/env bash
set -euo pipefail

image_ref=${1:-}
if [[ ! "$image_ref" =~ ^ghcr\.io/[a-z0-9._-]+/[a-z0-9._-]+@sha256:[a-f0-9]{64}$ ]]; then
    echo "Usage: bash deploy.sh ghcr.io/owner/image@sha256:<digest>" >&2
    exit 2
fi

container=api-session-10
backup=${container}-backup
port=8000

exec 9>"$HOME/.${container}.deploy.lock"
flock -w 120 9

container_exists() {
    docker container inspect "$1" >/dev/null 2>&1
}

wait_until_ready() {
    local name=$1 attempt http_code
    for ((attempt = 1; attempt <= 20; attempt++)); do
        if [[ "$(docker container inspect -f '{{.State.Running}}' "$name")" == true ]] &&
            http_code=$(curl --noproxy '*' --silent --max-time 2 --output /dev/null \
                --write-out '%{http_code}' "http://127.0.0.1:$port/readyz") &&
            [[ "$http_code" == 200 ]]; then
            return 0
        fi
        sleep 1
    done
    return 1
}

restore_backup() {
    if container_exists "$container"; then
        docker container rm -f "$container" || return 1
    fi
    if [[ "$(docker container inspect -f '{{.State.Running}}' "$backup")" != true ]]; then
        docker container start "$backup" || return 1
    fi
    wait_until_ready "$backup" || return 1
    docker container rename "$backup" "$container"
}

rollback_on_failure() {
    local status=$?
    trap - EXIT
    if ((status == 0)); then
        return
    fi

    if container_exists "$backup"; then
        echo "Deployment failed. Restoring the previous container." >&2
        if restore_backup; then
            echo "Rollback passed readiness." >&2
        else
            echo "Rollback failed. Inspect $backup on the VM." >&2
        fi
    elif [[ "$had_previous" == false ]]; then
        if container_exists "$container"; then
            docker container rm -f "$container" || echo "Failed to remove $container." >&2
        fi
        echo "First deployment failed. No previous container to restore." >&2
    fi
    exit "$status"
}

# Recover the previous container if an interrupted deployment left a backup.
if container_exists "$backup"; then
    echo "Recovering the previous container from an interrupted deployment."
    restore_backup
fi

# Keep the current service running if the registry pull fails.
docker image pull "$image_ref"

had_previous=false
if container_exists "$container"; then
    had_previous=true
fi
trap rollback_on_failure EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

if [[ "$had_previous" == true ]]; then
    docker container rename "$container" "$backup"
    docker container stop "$backup"
fi

docker run --detach --name "$container" --restart unless-stopped --pull never \
    --publish "$port:8000" "$image_ref"

if ! wait_until_ready "$container"; then
    docker container logs --tail 100 "$container" >&2 || true
    echo "Readiness failed for $image_ref." >&2
    exit 1
fi

if [[ "$had_previous" == true ]]; then
    docker container rm "$backup"
fi
trap - EXIT INT TERM HUP
echo "Deployment ready: $image_ref"
