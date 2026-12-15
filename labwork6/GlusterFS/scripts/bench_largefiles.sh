#!/usr/bin/env bash
set -euo pipefail

SERVERS="${1:?Usage: bench_largefiles.sh <servers> [num_files] [size_mb] [runs]}"
NUM_FILES="${2:-6}"
SIZE_MB="${3:-128}"
RUNS="${4:-3}"
MOUNT_DIR="/mnt/glusterfs"
BENCH_DIR="${MOUNT_DIR}/bench_large_${SERVERS}"
OUT_CSV="/opt/results/largefiles_${SERVERS}.csv"

mkdir -p /opt/results
echo "servers,run,num_files,size_mb_each,total_mb,write_mb_s,read_mb_s" > "$OUT_CSV"

for run in $(seq 1 "$RUNS"); do
    rm -rf "$BENCH_DIR"
    mkdir -p "$BENCH_DIR"

    # Parallel write via fio across NUM_FILES so DHT distributes files across replica subvolumes
    WRITE_JSON="/tmp/fio_write_${SERVERS}_${run}.json"
    if ! fio --name=large_job \
        --directory="$BENCH_DIR" \
        --nrfiles=1 \
        --size="${SIZE_MB}M" \
        --bs=1M \
        --rw=write \
        --ioengine=psync \
        --direct=1 \
        --numjobs="$NUM_FILES" \
        --group_reporting \
        --output-format=json \
        --output="$WRITE_JSON" >/dev/null 2>&1; then
        fio --name=large_job \
            --directory="$BENCH_DIR" \
            --nrfiles=1 \
            --size="${SIZE_MB}M" \
            --bs=1M \
            --rw=write \
            --ioengine=psync \
            --direct=0 \
            --fsync_on_close=1 \
            --numjobs="$NUM_FILES" \
            --group_reporting \
            --output-format=json \
            --output="$WRITE_JSON" >/dev/null
    fi

    # Remount client to flush FUSE / kernel page cache before read measurement
    /opt/scripts/mount_client.sh "$MOUNT_DIR" gluster1 gv0 >/dev/null
    for attempt in $(seq 1 10); do
        if [ -d "$BENCH_DIR" ]; then
            break
        fi
        sleep 1
    done

    READ_JSON="/tmp/fio_read_${SERVERS}_${run}.json"
    if ! fio --name=large_job \
        --directory="$BENCH_DIR" \
        --nrfiles=1 \
        --size="${SIZE_MB}M" \
        --bs=1M \
        --rw=read \
        --ioengine=psync \
        --direct=1 \
        --numjobs="$NUM_FILES" \
        --group_reporting \
        --output-format=json \
        --output="$READ_JSON" >/dev/null 2>&1; then
        fio --name=large_job \
            --directory="$BENCH_DIR" \
            --nrfiles=1 \
            --size="${SIZE_MB}M" \
            --bs=1M \
            --rw=read \
            --ioengine=psync \
            --direct=0 \
            --numjobs="$NUM_FILES" \
            --group_reporting \
            --output-format=json \
            --output="$READ_JSON" >/dev/null
    fi

    STATS=$(python3 - "$WRITE_JSON" "$READ_JSON" <<'PY'
import json, sys
with open(sys.argv[1]) as fw, open(sys.argv[2]) as fr:
    w = json.load(fw)["jobs"][0]["write"]["bw_bytes"] / (1024 * 1024)
    r = json.load(fr)["jobs"][0]["read"]["bw_bytes"] / (1024 * 1024)
print(f"{w:.2f},{r:.2f}")
PY
)
    TOTAL_MB=$((NUM_FILES * SIZE_MB))
    echo "${SERVERS},${run},${NUM_FILES},${SIZE_MB},${TOTAL_MB},${STATS}" >> "$OUT_CSV"
    echo "[servers=${SERVERS} run=${run}] total=${TOTAL_MB}MB write=${STATS%,*} MB/s read=${STATS#*,} MB/s"

    rm -rf "$BENCH_DIR"
done
