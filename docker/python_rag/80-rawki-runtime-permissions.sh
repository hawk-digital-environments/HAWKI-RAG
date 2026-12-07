#!/bin/bash

# Preserve host-only permissions on the bind-mounted local issuer trust bundle.
if [ -f /run/rawki-trust/ca-bundle.pem ]; then
    install -d /opt/rawki-trust &&
        install -m 0400 -o www-data /run/rawki-trust/ca-bundle.pem /opt/rawki-trust/ca-bundle.pem || exit 1
fi

shared_gid="${PIPELINE_SHARED_STORAGE_GID:-}"

if [ -n "$shared_gid" ]; then
    case "$shared_gid" in
        *[!0-9]*)
            echo "[RAWKI.entrypoint] PIPELINE_SHARED_STORAGE_GID must be numeric." >&2
            exit 1
            ;;
    esac

    if [ "$shared_gid" != "$(id -g www-data)" ]; then
        shared_group="$(getent group "$shared_gid" | cut -d: -f1)"
        if [ -z "$shared_group" ]; then
            shared_group="rawki-shared-$shared_gid"
            groupadd --gid "$shared_gid" "$shared_group"
        fi
        usermod --append --groups "$shared_group" www-data
    fi
fi

# Initialize the shared volume in the Python entrypoint. Never
# recursively change historical artifacts or grant access outside this mount.
if [ -d /shared ]; then
    shared_storage_group="${shared_gid:-$(id -g www-data)}"
    chown "www-data:$shared_storage_group" /shared
    chmod 2775 /shared
fi

for writable_dir in /home/rawki /app/rag_storage; do
    if [ -d "$writable_dir" ]; then
        chown -R www-data:www-data "$writable_dir"
    fi
done
