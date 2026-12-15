#!/usr/bin/env bash
set -euo pipefail

MOUNT_DIR="${1:-/mnt/glusterfs}"
TEST_DIR="${MOUNT_DIR}/func_test"

rm -rf "$TEST_DIR"
mkdir -p "$TEST_DIR"

echo "=== 1. Creating test files on GlusterFS mount ==="
echo "GlusterFS distributed replicated test alpha" > "${TEST_DIR}/alpha.txt"
echo "GlusterFS distributed replicated test bravo" > "${TEST_DIR}/bravo.txt"
echo "GlusterFS distributed replicated test charlie" > "${TEST_DIR}/charlie.txt"
dd if=/dev/urandom of="${TEST_DIR}/delta.bin" bs=1M count=8 status=none

echo "=== 2. Computing SHA-256 checksums ==="
sha256sum "${TEST_DIR}"/* | tee /opt/results/func_checksums_before.txt

echo "=== 3. Remounting to verify persistence and read integrity ==="
/opt/scripts/mount_client.sh "$MOUNT_DIR" gluster1 gv0
sha256sum -c /opt/results/func_checksums_before.txt

echo "=== 4. Listing mounted directory ==="
ls -lh "$TEST_DIR"
