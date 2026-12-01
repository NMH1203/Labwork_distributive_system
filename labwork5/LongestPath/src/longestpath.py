"""The Longest Path on the mini MapReduce framework of Practical Work 4.

Input : text files, one per machine; each line = one full path (output of `find /`).
Output: the longest path(s), all of them when several share the maximum length.
Length = number of characters of the path (len() of the decoded line).

Usage: python longestpath.py <file_or_dir>... [-m MAPPERS] [-r REDUCERS] [-o OUT_DIR]
"""
import argparse
import os
import sys

# Reuse the framework from PW4 instead of keeping a second copy.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "..", "..", "labwork4", "WordCount", "src"))
from mapreduce import run_job  # noqa: E402

KEY = "longest"  # one key -> one reducer sees every candidate


def mapper(line):
    """Map: one path -> (KEY, (length, path)). Only the newline is stripped."""
    path = line.rstrip("\r\n")
    if path:
        yield KEY, (len(path), path)


def keep_longest(key, values):
    """Combiner and reducer: keep every (length, path) with the maximum length."""
    best = max(n for n, _ in values)
    for n, p in sorted(set((n, p) for n, p in values if n == best)):
        yield key, (n, p)


def read_lines(paths):
    """Every line of every file (directories are walked recursively)."""
    for p in paths:
        files = ([os.path.join(r, f) for r, _, fs in os.walk(p) for f in fs]
                 if os.path.isdir(p) else [p])
        for fp in sorted(files):
            # newline="\n": paths may legally contain "\r"; only "\n" ends a record.
            with open(fp, encoding="utf-8", errors="replace", newline="\n") as f:
                yield from f


def positive(text):
    """argparse type: an int >= 1."""
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError(f"must be >= 1, got {n}")
    return n


def main():
    ap = argparse.ArgumentParser(description="MapReduce longest path")
    ap.add_argument("paths", nargs="+", help="input files or directories")
    ap.add_argument("-m", "--mappers", type=positive, default=4, help="number of map tasks M")
    ap.add_argument("-r", "--reducers", type=positive, default=2, help="number of reduce tasks R")
    ap.add_argument("-o", "--out", help="work dir for intermediate and output files (default: temp dir)")
    a = ap.parse_args()
    missing = [p for p in a.paths if not os.path.exists(p)]
    if missing:
        ap.error("input path not found: " + ", ".join(missing))

    result, workdir = run_job(read_lines(a.paths), mapper, keep_longest, a.mappers, a.reducers,
                              combiner=keep_longest, workdir=a.out)
    for _, (n, p) in sorted(result, key=lambda kv: kv[1][1]):
        print(f"{n}\t{p}")
    print(f"# intermediate + output files in {workdir}", file=sys.stderr)


if __name__ == "__main__":
    main()
