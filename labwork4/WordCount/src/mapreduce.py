"""A tiny MapReduce framework (one machine, many worker processes).

The master (run_job) drives the classic pipeline from the lecture:

    split input -> MAP (M tasks) -> combine -> partition -> intermediate
    files on local disk -> SHUFFLE & SORT -> REDUCE (R tasks) -> output 0..R-1

A job is defined by plain top-level functions (they must be picklable):
    mapper(record)            -> iterable of (key, value)
    reducer(key, values)      -> iterable of (key, value)   # output records
    combiner(key, values)     -> iterable of (key, value)   # optional mini reducer
    partitioner(key, R)       -> int in [0, R)              # optional

Keys must be JSON-serialisable and sortable; values JSON-serialisable
(tuples come back as lists after the disk round trip).
"""
import glob
import itertools
import json
import os
import tempfile
import zlib
from multiprocessing import Pool


def default_partitioner(key, n_reducers):
    # crc32 is the same in every process; Python's hash() is randomised per process.
    return zlib.crc32(str(key).encode("utf-8")) % n_reducers


def _group(pairs):
    """Sort (key, value) pairs by key and yield (key, [values])."""
    pairs = sorted(pairs, key=lambda kv: kv[0])
    for key, group in itertools.groupby(pairs, key=lambda kv: kv[0]):
        yield key, [v for _, v in group]


def _map_task(args):
    """Map task m: run mapper over its split, combine, partition, persist to disk."""
    m, split, mapper, combiner, partitioner, n_reducers, workdir = args
    pairs = [kv for record in split for kv in mapper(record)]
    if combiner:  # mini reducer on the mapper side: less data to shuffle
        pairs = [kv for key, values in _group(pairs) for kv in combiner(key, values)]
    buckets = [[] for _ in range(n_reducers)]
    for key, value in pairs:
        buckets[partitioner(key, n_reducers)].append((key, value))
    for r, bucket in enumerate(buckets):
        with open(os.path.join(workdir, f"map-{m}-part-{r}.json"), "w", encoding="utf-8") as f:
            json.dump(bucket, f, ensure_ascii=False)
    return len(pairs)


def _reduce_task(args):
    """Reduce task r: fetch part r of every map output, sort, group, reduce."""
    r, n_maps, reducer, workdir = args
    pairs = []
    for m in range(n_maps):  # only this job's map tasks, never stale files
        with open(os.path.join(workdir, f"map-{m}-part-{r}.json"), encoding="utf-8") as f:
            pairs.extend(json.load(f))
    out = [rec for key, values in _group(pairs) for rec in reducer(key, values)]
    with open(os.path.join(workdir, f"output-{r}.txt"), "w", encoding="utf-8") as f:
        f.writelines(f"{k}\t{v}\n" for k, v in out)
    return out


def run_job(inputs, mapper, reducer, n_mappers=4, n_reducers=2, combiner=None,
            partitioner=default_partitioner, workdir=None):
    """Master: split inputs into M splits, run M map tasks then R reduce tasks.

    Returns (merged output records of all reducers, workdir).
    """
    if n_mappers < 1 or n_reducers < 1:
        raise ValueError("n_mappers and n_reducers must be >= 1")
    records = list(inputs)
    workdir = workdir or tempfile.mkdtemp(prefix="mapreduce-")
    os.makedirs(workdir, exist_ok=True)
    for pattern in ("map-*-part-*.json", "output-*.txt"):  # leftovers of an earlier job
        for old in glob.glob(os.path.join(workdir, pattern)):
            os.remove(old)
    size = max(1, -(-len(records) // n_mappers))  # ceil: contiguous splits
    splits = [records[i:i + size] for i in range(0, len(records), size)] or [[]]
    with Pool(max(n_mappers, n_reducers)) as pool:
        pool.map(_map_task, [(m, s, mapper, combiner, partitioner, n_reducers, workdir)
                             for m, s in enumerate(splits)])
        # Barrier: every map task has finished before any reducer starts.
        outputs = pool.map(_reduce_task, [(r, len(splits), reducer, workdir) for r in range(n_reducers)])
    return [rec for out in outputs for rec in out], workdir
