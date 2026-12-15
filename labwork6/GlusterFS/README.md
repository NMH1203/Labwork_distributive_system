# Practical Work 6: GlusterFS (Docker Cluster)

Automated Docker-based setup, functional/HA validation, and performance benchmarks for a **Distributed Replicated** (`replica 2`) GlusterFS cluster across `2`, `4`, and `6` storage servers.

## Layout
- `docker/Dockerfile`: Ubuntu 24.04 with `glusterfs-server`, `glusterfs-client`, `fio`, `python3`, `attr`.
- `docker/docker-compose.yml`: Bridge network `gluster-net`, servers `gluster1`..`gluster6`, and FUSE client `gluster-client`.
- `scripts/setup_pool_and_vol.sh`: Peer probe (`gluster peer probe`), volume creation (`gluster volume create gv0 replica 2 ...`), and start.
- `scripts/mount_client.sh`: Native GlusterFS FUSE mount (`mount -t glusterfs`).
- `scripts/test_functional.sh`: Data integrity (`sha256sum`) and read/write verification.
- `scripts/bench_smallfiles.py`: Multi-threaded small-file benchmark (`accesses/s`: create, stat, read, delete with remount cache flush).
- `scripts/bench_largefiles.sh`: Multi-file sequential large-file benchmark (`fio` + remount cache flush, reporting `MB/s`).
- `scripts/summarize_results.py`: Aggregates CSV outputs in `results/` into summary metrics and `pgfplots` coordinates.
- `run_lab6.ps1`: End-to-end PowerShell runner targeting a Docker context (default: `remote-host`).

## Run
```powershell
cd labwork6\GlusterFS
.\run_lab6.ps1 -Context remote-host
py -3 scripts\summarize_results.py --results-dir results
```
