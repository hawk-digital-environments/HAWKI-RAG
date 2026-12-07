#!/usr/bin/env bash
# Docker access stays with the host's configured CLI and context.
set -euo pipefail
mode=$1
shift
here=$(cd "$(dirname "$0")" && pwd)
compose=("$@")

if [[ $mode == verify ]]; then
    records=$("${compose[@]}" run --rm --no-deps --pull never -T --entrypoint python \
        -v "$here/check_installation.py:/verify.py:ro" rag_backend /verify.py)
    [[ -n $records ]] || exit 0
    # Pre-marker archives identify the original public rows by digest.
    # Only PostgreSQL's own administrator reads them. Stream directly into
    # the verifier so neither the rows nor their keys enter deployment logs.
    service_database=$("${compose[@]}" exec -T postgres sh -ec \
        'exec psql -XAtq -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$1"' \
        psql 'SELECT json_build_array(current_database(), extract(epoch FROM pg_postmaster_start_time()))::text')
    [[ ${records%%$'\n'*} == "$service_database" ]] || { echo "Historical evidence uses a different database" >&2; exit 1; }
    while IFS=$'\t' read -r table digest key; do
        printf '%s\n' "$digest"
        "${compose[@]}" exec -T postgres sh -ec \
            'exec psql -XAtq -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"' \
            psql -v "table=$table" -v "key=$key" <<'SQL'
BEGIN READ ONLY;
SELECT coalesce(json_agg(to_jsonb(t)), '[]') FROM public.:"table" t WHERE to_jsonb(t) @> :'key'::jsonb;
ROLLBACK;
SQL
    done <<< "${records#*$'\n'}" | "${compose[@]}" run --rm --no-deps --pull never -T --entrypoint python \
        -v "$here/check_installation.py:/verify.py:ro" rag_backend /verify.py --compare
    exit 0
fi

parser=(python3 "$here/check_storage.py")
model=$("${compose[@]}" config --no-env-resolution --format json)
project=$("${parser[@]}" project <<< "$model")
label="label=com.docker.compose.project=$project"
ids=$(docker ps -aq --filter "$label")
mounted=
if [[ -n $ids ]]; then
    # IDs come from Docker's hexadecimal ID listing.
    mounted=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.service"}} {{json .Mounts}}' $ids)
fi
all_volumes=$(docker volume ls -q)
project_volumes=$(docker volume ls -q --filter "$label")
previous=$project_volumes
material="$HOME/.local/share/rawki"
if [[ $mode == disposable && -e $material ]]; then previous=credentials; fi
result=$("${parser[@]}" volumes "$mode" "$all_volumes" "$mounted" "$previous" <<< "$model")
[[ -n $result ]] || exit 0
read -r volume pg_image <<< "$result"
if [[ $mode == managed ]]; then
    "${compose[@]}" config --format json | "${parser[@]}" managed
fi
if [[ $mode == disposable ]]; then
    for file in backend.env issuer/ca.key issuer/signing.pem issuer/server.key management-client.secret hawki-client.secret; do
        [[ -s $material/$file ]] || { echo "Restore $material/$file from the installation backup" >&2; exit 1; }
    done
    if [[ ! -s $material/worker-callback.env ]]; then
        "${compose[@]}" config --format json | "${parser[@]}" callback
    fi
fi
docker run --rm --network none --pull missing --entrypoint sh \
    --mount "type=volume,source=$volume,target=/cluster,readonly" "$pg_image" \
    -ec 'test "$(cat /cluster/PG_VERSION)" = 16'
