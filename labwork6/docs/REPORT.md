# Report: Distributed Replicated Storage with GlusterFS

Course: Introduction to Distributed Systems – Practical Work 6

Student name: Nguyen Minh Hoang  
Student ID: 2410315

---

# Introduction

The objective of this practical work is to deploy a GlusterFS cluster, form a Trusted Storage Pool, create a Distributed Replicated (`replica 2`) volume, and benchmark small-file accesses/s and large-file read speed (MB/s) across 2, 4, and 6 storage servers [1, 2].

# Overview

- **Environment**: Remote Docker Desktop host (`x86_64`, 24 vCPUs, 8 GB RAM), Ubuntu 24.04 containers with GlusterFS 11.1, `fio` 3.36, and Python 3.12.
- **Topology**: `gluster1`..`gluster6` (privileged servers running `glusterd --no-daemon`, each exporting `/bricks/gv0` backed by a Docker volume) + `gluster-client` mounting `gluster1:/gv0` via FUSE at `/mnt/glusterfs`.
- **Configurations tested**: 2 servers (`1 x 2` Replicate), 4 servers (`2 x 2` Distributed-Replicate), and 6 servers (`3 x 2` Distributed-Replicate).

# Deployment Commands

```bash
# On gluster1 (4-server example)
gluster peer probe gluster2
gluster peer probe gluster3
gluster peer probe gluster4
gluster peer status
gluster pool list

gluster volume create gv0 replica 2 transport tcp \
  gluster1:/bricks/gv0 gluster2:/bricks/gv0 \
  gluster3:/bricks/gv0 gluster4:/bricks/gv0 force
gluster volume start gv0
gluster volume info gv0
gluster volume status gv0

# On gluster-client
mkdir -p /mnt/glusterfs
mount -t glusterfs gluster1:/gv0 /mnt/glusterfs
df -h /mnt/glusterfs
```

Verified on 4 servers (`results/setup_4.log`, `results/mount_4.log`):
- `Type: Distributed-Replicate`, `Number of Bricks: 2 x 2 = 4`, `Status: Started`, all 4 bricks and 4 self-heal daemons `Online: Y`.
- Mounted capacity: `gluster1:/gv0  2.0T  102G  1.8T  6% /mnt/glusterfs`.

# Functional and High-Availability Testing

Verified on the 4-server cluster (`results/ha_4.log`):
- **DHT brick distribution**: `alpha.txt` and `bravo.txt` were stored exclusively on Replica Set 1 (`gluster1`, `gluster2`); `charlie.txt` and `delta.bin` (8 MB) were stored exclusively on Replica Set 2 (`gluster3`, `gluster4`).
- **Failover**: After `docker stop gluster2`, all 4 SHA-256 checksums passed (`OK`) and writing `failover.txt` succeeded (`written during outage`).
- **Self-heal**: After `docker start gluster2` and `gluster volume heal gv0 full`, `gluster volume heal gv0 info` reported `Status: Connected` and `Number of entries: 0` on all 4 bricks.

# Benchmarks

Each configuration (2, 4, and 6 servers) was rebuilt with clean volumes and measured across 3 runs from `gluster-client` with FUSE remounts to flush client caches:
- **Small files**: 1,000 files × 4 KB, 8 worker threads (`create`, `stat`, `read`, `delete`), reported in **accesses/s**.
- **Large files**: 6 files × 128 MB (768 MB total), `fio` (`bs=1M`, `ioengine=psync`, `direct=1`, 6 parallel jobs), reported in **MB/s**.

| Servers | Small Files (accesses/s) | Create (ops/s) | Stat (ops/s) | Read (ops/s) | Large-File Read (MB/s) | Large-File Write (MB/s) |
|---:|---:|---:|---:|---:|---:|---:|
| 2 | 1919.17 ± 30.45 | 926.60 | 3922.40 | 3388.47 | 530.52 ± 2.32 | 141.14 |
| 4 | 1908.15 ± 24.06 | 925.02 | 3608.48 | 3364.73 | 531.49 ± 0.37 | 141.18 |
| 6 | 1953.96 ± 41.57 | 961.81 | 3718.32 | 3486.85 | 532.35 ± 0.76 | 139.70 |

## Discussion

- Small-file throughput stayed around 1908–1954 accesses/s (peaking at 1953.96 accesses/s with 6 servers); `create` (~925–962 ops/s) is ~3.6× slower than `read` (~3365–3487 ops/s) due to synchronous `replica 2` metadata/xattr writes.
- Large-file sequential read speed averaged ~530.52–532.35 MB/s (~3.8× faster than ~141 MB/s replicated writes) and plateaued because all containers share one Docker Desktop host disk and virtual bridge.

# Limitations

- All server containers share one physical disk, CPU, and virtual bridge on a single Docker Desktop host.
- Privileged containers are required for `/dev/fuse` and `trusted.*` xattrs.
- Only single-client FUSE throughput was measured.

# References

1. GlusterFS Project, *gluster/glusterfs: Gluster Filesystem*, GitHub: https://github.com/gluster/glusterfs
2. Gluster Community, *Gluster Documentation*: https://docs.gluster.org/en/latest/
