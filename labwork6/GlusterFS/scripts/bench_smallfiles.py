#!/usr/bin/env python3
"""Small-file benchmark for GlusterFS FUSE mount (measures accesses/s)."""
import argparse
import csv
import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor


def remount(cmd):
    if cmd:
        subprocess.run(cmd, shell=True, check=True)


def create_worker(args):
    paths, payload = args
    for p in paths:
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
        try:
            os.write(fd, payload)
        finally:
            os.close(fd)


def read_worker(paths):
    total_bytes = 0
    for p in paths:
        fd = os.open(p, os.O_RDONLY)
        try:
            data = os.read(fd, 65536)
            total_bytes += len(data)
        finally:
            os.close(fd)
    return total_bytes


def stat_worker(paths):
    for p in paths:
        os.stat(p)


def delete_worker(paths):
    for p in paths:
        os.unlink(p)


def chunk_list(items, n):
    return [items[i::n] for i in range(n) if items[i::n]]


def run_once(bench_dir, num_files, file_size, workers, remount_cmd):
    if os.path.exists(bench_dir):
        shutil.rmtree(bench_dir)
    os.makedirs(bench_dir, exist_ok=True)

    paths = [os.path.join(bench_dir, f"sf_{i:05d}.dat") for i in range(num_files)]
    shards = chunk_list(paths, workers)
    payload = b"G" * file_size

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(create_worker, [(s, payload) for s in shards]))
    t_create = time.perf_counter() - t0

    remount(remount_cmd)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(stat_worker, shards))
    t_stat = time.perf_counter() - t0

    remount(remount_cmd)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        bytes_read = sum(ex.map(read_worker, shards))
    t_read = time.perf_counter() - t0

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(delete_worker, shards))
    t_delete = time.perf_counter() - t0

    shutil.rmtree(bench_dir, ignore_errors=True)

    total_ops = num_files * 4
    total_time = t_create + t_stat + t_read + t_delete
    return {
        "create_s": t_create,
        "stat_s": t_stat,
        "read_s": t_read,
        "delete_s": t_delete,
        "create_ops_s": num_files / t_create,
        "stat_ops_s": num_files / t_stat,
        "read_ops_s": num_files / t_read,
        "delete_ops_s": num_files / t_delete,
        "overall_accesses_s": total_ops / total_time,
        "bytes_read": bytes_read,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mount", default="/mnt/glusterfs")
    ap.add_argument("--servers", type=int, required=True)
    ap.add_argument("--files", type=int, default=1000)
    ap.add_argument("--size", type=int, default=4096)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--remount-cmd", default="")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    bench_dir = os.path.join(args.mount, f"bench_small_{args.servers}")
    os.makedirs(os.path.dirname(args.out), exist_ok=True)

    rows = []
    for run_id in range(1, args.runs + 1):
        res = run_once(bench_dir, args.files, args.size, args.workers, args.remount_cmd)
        res["servers"] = args.servers
        res["run"] = run_id
        res["files"] = args.files
        res["size_bytes"] = args.size
        res["workers"] = args.workers
        rows.append(res)
        print(
            f"[servers={args.servers} run={run_id}] "
            f"create={res['create_ops_s']:.2f}/s "
            f"stat={res['stat_ops_s']:.2f}/s "
            f"read={res['read_ops_s']:.2f}/s "
            f"delete={res['delete_ops_s']:.2f}/s "
            f"overall={res['overall_accesses_s']:.2f} accesses/s",
            flush=True,
        )

    fieldnames = [
        "servers", "run", "files", "size_bytes", "workers",
        "create_s", "stat_s", "read_s", "delete_s",
        "create_ops_s", "stat_ops_s", "read_ops_s", "delete_ops_s",
        "overall_accesses_s", "bytes_read",
    ]
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    avg_overall = sum(r["overall_accesses_s"] for r in rows) / len(rows)
    avg_read = sum(r["read_ops_s"] for r in rows) / len(rows)
    avg_create = sum(r["create_ops_s"] for r in rows) / len(rows)
    print(
        f"[servers={args.servers} MEAN] create={avg_create:.2f}/s "
        f"read={avg_read:.2f}/s overall={avg_overall:.2f} accesses/s",
        flush=True,
    )


if __name__ == "__main__":
    main()
