#!/usr/bin/env bash
set -euo pipefail

NUM_SERVERS="${1:-4}"
VOL_NAME="${2:-gv0}"

if [ "$NUM_SERVERS" -lt 2 ] || [ $((NUM_SERVERS % 2)) -ne 0 ]; then
    echo "Error: NUM_SERVERS must be an even number >= 2 for replica 2 (got: $NUM_SERVERS)" >&2
    exit 1
fi

echo "=== Waiting for glusterd on gluster1..gluster${NUM_SERVERS} ==="
for i in $(seq 1 "$NUM_SERVERS"); do
    host="gluster${i}"
    for attempt in $(seq 1 30); do
        if getent hosts "$host" >/dev/null 2>&1; then
            break
        fi
        sleep 1
    done
done

for attempt in $(seq 1 30); do
    if gluster peer status >/dev/null 2>&1; then
        break
    fi
    sleep 1
done

echo "=== Probing peers ==="
for i in $(seq 2 "$NUM_SERVERS"); do
    host="gluster${i}"
    for attempt in $(seq 1 20); do
        if gluster peer probe "$host"; then
            break
        fi
        sleep 1
    done
done

EXPECTED_PEERS=$((NUM_SERVERS - 1))
echo "=== Waiting for ${EXPECTED_PEERS} peers to be Connected ==="
for attempt in $(seq 1 30); do
    CONNECTED=$(gluster peer status | grep -c "Peer in Cluster (Connected)" || true)
    if [ "$CONNECTED" -eq "$EXPECTED_PEERS" ]; then
        break
    fi
    sleep 1
done

echo "=== gluster peer status ==="
gluster peer status
echo "=== gluster pool list ==="
gluster pool list

BRICKS=""
for i in $(seq 1 "$NUM_SERVERS"); do
    BRICKS="${BRICKS} gluster${i}:/bricks/${VOL_NAME}"
done

echo "=== Creating Distributed Replicated Volume (${VOL_NAME}, replica 2, ${NUM_SERVERS} bricks) ==="
# shellcheck disable=SC2086
gluster volume create "$VOL_NAME" replica 2 transport tcp $BRICKS force

echo "=== Starting Volume ${VOL_NAME} ==="
gluster volume start "$VOL_NAME"
sleep 3

echo "=== gluster volume info ${VOL_NAME} ==="
gluster volume info "$VOL_NAME"

echo "=== gluster volume status ${VOL_NAME} ==="
gluster volume status "$VOL_NAME"
