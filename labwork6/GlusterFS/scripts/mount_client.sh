#!/usr/bin/env bash
set -euo pipefail

MOUNT_DIR="${1:-/mnt/glusterfs}"
SERVER_HOST="${2:-gluster1}"
VOL_NAME="${3:-gv0}"

mkdir -p "$MOUNT_DIR"

if mountpoint -q "$MOUNT_DIR"; then
    umount "$MOUNT_DIR" || umount -l "$MOUNT_DIR"
    sleep 1
fi

echo "=== Mounting ${SERVER_HOST}:/${VOL_NAME} at ${MOUNT_DIR} ==="
for attempt in $(seq 1 10); do
    if mount -t glusterfs "${SERVER_HOST}:/${VOL_NAME}" "$MOUNT_DIR"; then
        sleep 2
        df -h "$MOUNT_DIR"
        exit 0
    fi
    sleep 2
done

echo "Failed to mount ${SERVER_HOST}:/${VOL_NAME} after 10 attempts" >&2
exit 1
