#!/usr/bin/env bash
set -euo pipefail

ROLE="${GLUSTER_ROLE:-server}"

mkdir -p /bricks/gv0 /mnt/glusterfs /var/run/gluster /var/log/glusterfs /opt/results

if [ "$ROLE" = "client" ]; then
    exec tail -f /dev/null
fi

# Start glusterd in foreground so Docker tracks the daemon lifecycle
exec glusterd --no-daemon --log-file=/var/log/glusterfs/glusterd.log
