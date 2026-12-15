# Report: Distributed Replicated Storage with GlusterFS

Course: Introduction to Distributed Systems – Practical Work 6

Members:
- Nguyen Minh Hoang (2410315)
- Member 2 (Student ID)

---

# Introduction

This practical work sets up a GlusterFS Trusted Storage Pool, creates a Distributed Replicated (`replica 2`) volume, and benchmarks small-file accesses/s and large-file read speed (MB/s) across 2, 4, and 6 servers [1, 2].

# Overview

- **Environment**: Remote Docker Desktop host (`x86_64`, 24 vCPUs, 8 GB RAM), Ubuntu 24.04 containers (GlusterFS 11.1, `fio` 3.36, Python 3.12).
- **Topology**: `gluster1`..`gluster6` (privileged servers running `glusterd --no-daemon`, brick `/bricks/gv0` on a Docker volume) + `gluster-client` mounting `gluster1:/gv0` at `/mnt/glusterfs`.
- **Tested sizes**: 2 servers (`1 x 2`), 4 servers (`2 x 2`), and 6 servers (`3 x 2`).

# Deployment Commands

```bash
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

mkdir -p /mnt/glusterfs
mount -t glusterfs gluster1:/gv0 /mnt/glusterfs
df -h /mnt/glusterfs
```

Observed on 4 servers (`setup_4.log`, `mount_4.log`): `Type: Distributed-Replicate`, `2 x 2 = 4` bricks, all bricks and self-heal daemons `Online: Y`, mounted size `2.0T`.

# Functional and Failover Verification

On 4 servers (`ha_4.log`):
- `alpha.txt`, `bravo.txt` landed on `gluster1`/`gluster2`; `charlie.txt`, `delta.bin` (8 MB) landed on `gluster3`/`gluster4`.
- Stopping `gluster2`: all 4 SHA-256 checks passed (`OK`) and `failover.txt` wrote cleanly.
- Restarting `gluster2` + `gluster volume heal gv0 full`: all 4 bricks returned `Number of entries: 0`.

# Benchmarks

3 runs per configuration on clean volumes with FUSE remounts to flush client caches:
- **Small files**: 1,000 × 4 KB files, 8 threads (`create`, `stat`, `read`, `delete`).
- **Large files**: 6 × 128 MB files (768 MB total), `fio` (`bs=1M`, `psync`, `direct=1`, 6 jobs).

| Servers | Small Files (accesses/s) | Create (ops/s) | Stat (ops/s) | Read (ops/s) | Large-File Read (MB/s) | Large-File Write (MB/s) |
|---:|---:|---:|---:|---:|---:|---:|
| 2 | 1919.17 ± 30.45 | 926.60 | 3922.40 | 3388.47 | 530.52 ± 2.32 | 141.14 |
| 4 | 1908.15 ± 24.06 | 925.02 | 3608.48 | 3364.73 | 531.49 ± 0.37 | 141.18 |
| 6 | 1953.96 ± 41.57 | 961.81 | 3718.32 | 3486.85 | 532.35 ± 0.76 | 139.70 |

## Observations

- Small files stayed near 1908–1954 accesses/s; `create` (~925–962 ops/s) is slower than `read` (~3365–3487 ops/s) due to synchronous replication and metadata writes.
- Large-file read speed stayed near 530.52–532.35 MB/s (~3.8× faster than ~141 MB/s replicated writes) because containers share one host disk/bridge and one FUSE client.

# Limitations

- All containers share one physical disk and virtual bridge on a single host.
- Privileged containers are required for `/dev/fuse` and `trusted.*` xattrs.
- Only single-client load was tested.

# Who Does What

| Member | Responsibilities |
|---|---|
| Nguyen Minh Hoang (2410315) | Docker environment (`Dockerfile`, `docker-compose.yml`), Trusted Storage Pool and Distributed-Replicate volume scripts, functional/failover tests, LaTeX report structure and assembly. |
| Member 2 (Student ID) | Small-file (`bench_smallfiles.py`) and large-file (`bench_largefiles.sh`) benchmark scripts, multi-server runs (2, 4, 6 servers), result aggregation (`summarize_results.py`), plots and analysis. |

# References

1. GlusterFS Project, *gluster/glusterfs: Gluster Filesystem*, GitHub: https://github.com/gluster/glusterfs
2. Gluster Community, *Gluster Documentation*: https://docs.gluster.org/en/latest/
