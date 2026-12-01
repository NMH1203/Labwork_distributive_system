"""Word Count on the mini MapReduce framework.

Usage: python wordcount.py <file_or_dir>... [-m MAPPERS] [-r REDUCERS] [-o OUT_DIR]
"""
import argparse
import operator
import os
import re
import sys
from functools import reduce

from mapreduce import run_job

# A word = a run of ASCII letters: "witch-bitches," -> witch, bitches.
# Split before lowercasing, because lower() can turn one non-ASCII letter into ASCII ones.
NON_LETTERS = re.compile(r"[^A-Za-z]+")


def mapper(line):
    """Map: one input line -> (word, 1) for every word in it."""
    return map(lambda w: (w.lower(), 1), filter(None, NON_LETTERS.split(line)))


def reducer(word, counts):
    """Reduce (also used as combiner): (word, [c1, c2, ...]) -> (word, c1 + c2 + ...)."""
    yield word, reduce(operator.add, counts)


def read_lines(paths):
    """Every line of every file (directories are walked recursively)."""
    for p in paths:
        files = ([os.path.join(r, f) for r, _, fs in os.walk(p) for f in fs]
                 if os.path.isdir(p) else [p])
        for fp in sorted(files):
            with open(fp, encoding="utf-8", errors="replace") as f:
                yield from f


def positive(text):
    """argparse type: an int >= 1."""
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError(f"must be >= 1, got {n}")
    return n


def main():
    ap = argparse.ArgumentParser(description="MapReduce word count")
    ap.add_argument("paths", nargs="+", help="input files or directories")
    ap.add_argument("-m", "--mappers", type=positive, default=4, help="number of map tasks M")
    ap.add_argument("-r", "--reducers", type=positive, default=2, help="number of reduce tasks R")
    ap.add_argument("-o", "--out", help="work dir for intermediate and output files (default: temp dir)")
    a = ap.parse_args()
    missing = [p for p in a.paths if not os.path.exists(p)]
    if missing:
        ap.error("input path not found: " + ", ".join(missing))

    result, workdir = run_job(read_lines(a.paths), mapper, reducer, a.mappers, a.reducers,
                              combiner=reducer, workdir=a.out)
    for word, n in sorted(result, key=lambda kv: (-kv[1], kv[0])):
        print(f"{word}\t{n}")
    print(f"# intermediate + output files in {workdir}", file=sys.stderr)


if __name__ == "__main__":
    main()
