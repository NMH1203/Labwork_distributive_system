# Report: Word Count with MapReduce

Course: Introduction to Distributed Systems – Practical Work 4

Student name: Nguyen Minh Hoang  
Student ID: 2410315

---

# Introduction

The goal of this work is to implement the Word Count example with a MapReduce framework: the input is a text file, and the output is the number of occurrences of each word. The code is in a new directory called `WordCount`. Our objectives are:

1.  to write a small MapReduce framework that follows the architecture of the lecture: split, Map phase, Shuffle & Sort, Reduce phase;

2.  to write the Word Count job as one `map()` and one `reduce()` function on top of it;

3.  to check the result on the examples of the lecture and against an independent count.

## Why our own MapReduce implementation

The lecture names Google’s internal MapReduce, Apache Hadoop and Amazon Elastic MapReduce, and notes that there is no MapReduce framework for C/C++, so one has to be invented. We wrote our own small framework in **Python 3**, using only the standard library:

- `map()` is built into Python and `reduce()` is in the standard module `functools`: the same two operations the model is named after \[1\]. The Word Count mapper and reducer are written with them;

- the `multiprocessing` module runs map and reduce tasks in separate worker processes, so the tasks really run in parallel on the cores of one machine;

- the whole framework is one file of fewer than 90 lines, so every step of the model (split, map, combine, partition, shuffle & sort, reduce) is visible in the code, which is the point of this exercise;

- no cluster, Java or Hadoop installation is needed.

The price is that the framework runs on one machine only (see Section 7).

# Overview

## System organization

The *master* is the function `run_job`. It reads the input lines, cuts them into at most M splits, and gives the work to a pool of worker processes: first one map task per split, then R reduce tasks (Figure 1). Intermediate results are written to files on local disk, as in the lecture’s architecture.

```mermaid
flowchart LR
    S0[split 0] --> M0[map 0]
    S1[split 1] --> M1[map 1]
    M0 --> F00[map-0-part-0] --> R0[reduce 0]
    M0 --> F01[map-0-part-1] --> R1[reduce 1]
    M1 --> F10[map-1-part-0] --> R0
    M1 --> F11[map-1-part-1] --> R1
    R0 --> O0[output-0.txt]
    R1 --> O1[output-1.txt]
```

*Figure 1. Architecture of the framework with M = 2 map tasks and R = 2 reduce tasks. Map task m writes one file per reducer (intermediate files on local disk); reduce task r reads file part-r of every map task.*

| Role | Code | Work |
|:---|:---|:---|
| Master | `run_job` | reads the input, makes the splits, starts the map tasks, waits for all of them, starts the reduce tasks, merges the outputs |
| Map task | `_map_task` | mapper, combiner, partitioner; writes R intermediate files |
| Reduce task | `_reduce_task` | reads its part of every map output, sorts, groups, reducer; writes `output-r.txt` |
| Workers | `multiprocessing.Pool` | max(M, R) processes that run the tasks |

Roles in the framework.

## Program structure

```
labwork4/
  WordCount/
    src/mapreduce.py     the framework (master, map task, reduce task)
    src/wordcount.py     the Word Count job and its command line
    data/slide_example1.txt, data/slide_example2.txt
    README.md            how to run
  docs/04.word.count.tex
```

The framework does not know anything about words. A job is described by plain functions: `mapper(record)`, `reducer(key, values)` and, if wanted, `combiner(key, values)` and `partitioner(key, R)`. The same framework is reused unchanged in Practical Work 5.

# Framework Design

## Split

The master reads all input lines (a directory is read file by file) and cuts the list into contiguous splits of ceil(n/M) lines, which gives at most M splits (fewer when the input is short). There is one map task per split. One record is one line.

## Map phase, combine and partition

Each map task calls `mapper` on every line of its split and collects the ⟨key, value⟩ pairs. If a combiner is given, the task sorts its pairs by key and applies the combiner to each group: a “mini reducer” that makes the data smaller before the shuffle. Then the partitioner chooses a reducer for each key:
`r = crc32(key) mod R`
CRC-32 gives the same number in every process. Python’s built-in `hash()` would not, because it is randomised per process, and the same word could then go to two reducers. The task writes R files `map-m-part-r.json`.

## Barrier, shuffle and sort

The master starts the reduce tasks only after `pool.map` has returned for all map tasks. Reduce task r then reads file `part-r` of every map task of the job, sorts all pairs by key and groups the values of equal keys (`itertools.groupby`). Because one key always goes to one reducer, every reducer sees all values of its keys.

## Reduce phase and output

The reducer is called once per key with the list of its values. Reduce task r writes its results to `output-r.txt` and returns them to the master, which merges the R results. All files stay in the work directory (`-o`, or a new temporary directory), so they can be inspected after the job. Old `map-*` and `output-*` files in that directory are deleted when a job starts.

# Mapper and Reducer

## Mapper

A word is a run of ASCII letters. The mapper splits a line at every character that is not an ASCII letter, so `witch-bitches,` gives `witch` and `bitches`, lowercases each word and emits ⟨word, 1⟩ with the built-in `map()`:

*Mapper (wordcount.py).*

```
NON_LETTERS = re.compile(r"[^A-Za-z]+")

def mapper(line):
    return map(lambda w: (w.lower(), 1), filter(None, NON_LETTERS.split(line)))
```

## Reducer and combiner

The reducer adds the counts of one word with `functools.reduce`. Addition is associative and commutative, so the same function is also used as the combiner: a map task first adds the counts of its own split, and the reducer then adds these partial counts.

*Reducer, also used as combiner (wordcount.py).*

```
def reducer(word, counts):
    yield word, reduce(operator.add, counts)
```

## Worked example

Figure 2 follows the first example of the lecture through a run with M=2 and R=2. Each line is one split. The pairs in the middle are the real contents of the intermediate files of this run (first listing of Section 6.2).

```mermaid
flowchart LR
    L1["split 0<br/>three witches watch three swatch watches"] --> A["map-0-part-0<br/>(watch,1) (watches,1)"]
    L1 --> B["map-0-part-1<br/>(swatch,1) (three,2) (witches,1)"]
    L2["split 1<br/>which witch watches which swatch watch"] --> C["map-1-part-0<br/>(watch,1) (watches,1)"]
    L2 --> D["map-1-part-1<br/>(swatch,1) (which,2) (witch,1)"]
    A --> R0["reduce 0<br/>watch: [1,1]<br/>watches: [1,1]"]
    C --> R0
    B --> R1["reduce 1<br/>swatch: [1,1] three: [2]<br/>which: [2] witch: [1] witches: [1]"]
    D --> R1
    R0 --> O0["output-0<br/>watch 2, watches 2"]
    R1 --> O1["output-1<br/>swatch 2, three 2, which 2,<br/>witch 1, witches 1"]
```

*Figure 2. Word Count of the lecture's first example, M = 2, R = 2. The combiner has already merged the two "three" of split 0 and the two "which" of split 1. The final counts are those of the lecture.*

# Implementation

## Map task

*Map task (mapreduce.py).*

```
def _map_task(args):
    m, split, mapper, combiner, partitioner, n_reducers, workdir = args
    pairs = [kv for record in split for kv in mapper(record)]
    if combiner:
        pairs = [kv for key, values in _group(pairs) for kv in combiner(key, values)]
    buckets = [[] for _ in range(n_reducers)]
    for key, value in pairs:
        buckets[partitioner(key, n_reducers)].append((key, value))
    for r, bucket in enumerate(buckets):
        with open(os.path.join(workdir, f"map-{m}-part-{r}.json"), "w", encoding="utf-8") as f:
            json.dump(bucket, f, ensure_ascii=False)
    return len(pairs)
```

## Reduce task

*Reduce task (mapreduce.py).*

```
def _reduce_task(args):
    r, n_maps, reducer, workdir = args
    pairs = []
    for m in range(n_maps):
        with open(os.path.join(workdir, f"map-{m}-part-{r}.json"), encoding="utf-8") as f:
            pairs.extend(json.load(f))
    out = [rec for key, values in _group(pairs) for rec in reducer(key, values)]
    with open(os.path.join(workdir, f"output-{r}.txt"), "w", encoding="utf-8") as f:
        f.writelines(f"{k}\t{v}\n" for k, v in out)
    return out
```

## Master

*Master (mapreduce.py).*

```
def run_job(inputs, mapper, reducer, n_mappers=4, n_reducers=2, combiner=None,
            partitioner=default_partitioner, workdir=None):
    if n_mappers < 1 or n_reducers < 1:
        raise ValueError("n_mappers and n_reducers must be >= 1")
    records = list(inputs)
    workdir = workdir or tempfile.mkdtemp(prefix="mapreduce-")
    os.makedirs(workdir, exist_ok=True)
    for pattern in ("map-*-part-*.json", "output-*.txt"):
        for old in glob.glob(os.path.join(workdir, pattern)):
            os.remove(old)
    size = max(1, -(-len(records) // n_mappers))
    splits = [records[i:i + size] for i in range(0, len(records), size)] or [[]]
    with Pool(max(n_mappers, n_reducers)) as pool:
        pool.map(_map_task, [(m, s, mapper, combiner, partitioner, n_reducers, workdir)
                             for m, s in enumerate(splits)])
        outputs = pool.map(_reduce_task, [(r, len(splits), reducer, workdir) for r in range(n_reducers)])
    return [rec for out in outputs for rec in out], workdir
```

Design choices:

- all job functions are top-level functions, because `multiprocessing` sends them to the workers by pickling;

- intermediate files are JSON lists of [key, value] pairs, so they can be read by eye;

- a reduce task opens only the files of the map tasks of the current job, never every `map-*` file it finds;

- `-m` and `-r` must be at least 1, and missing input paths are reported before the job starts.

## Usage

*Command lines (run from labwork4/WordCount/src).*

```
python3 wordcount.py <file_or_dir>... [-m MAPPERS] [-r REDUCERS] [-o OUT]
python3 wordcount.py ../data/slide_example2.txt -m 3 -r 2
```

The result goes to standard output as `word<TAB>count`, sorted by count (highest first) and then by word. The work directory is printed on standard error.

# Testing

## Environment and method

All tests ran on one machine: Ubuntu 24.04.3 LTS on WSL2 (kernel 6.18), Python 3.12.3, 4 logical CPUs (`nproc`), 7862 MiB of memory. Results were compared with an independent count made by standard Unix tools:

```
tr -cs 'a-zA-Z' '\n' < FILE | tr A-Z a-z | grep -v '^$' | sort | uniq -c
```

A run on several machines was **not** tested, because the framework runs on one machine.

| # | Test | Expected result | Result |
|:--:|:---|:---|:---|
| 1 | First example of the lecture | the 7 counts of the lecture | Passed |
| 2 | Second example of the lecture | the 10 counts shown in the lecture; the rest equal to the independent count | Passed |
| 3 | Same input with (M,R) = (1,1), (2,3), (4,2), (8,8), (50,3), (1,7); 50 is more than the 8 input lines | identical output | Passed |
| 4 | 50 MB generated text (685 291 lines), (1,1) and (4,4) | identical to the independent count | Passed |
| 5 | Empty file, only punctuation, no final newline, CRLF line ends, mixed case | correct counts | Passed |
| 6 | Work directory after M=3, R=2 | 6 intermediate files, 2 outputs, each key in one partition only | Passed |
| 7 | Same work directory reused with a smaller M | no counts from the earlier job | Passed |
| 8 | Non-ASCII letters (`café`, dotted capital I, Kelvin sign) | same words as the independent count | Passed |
| 9 | `-m 0`, `-r 0`, missing input file | error message, exit code 2 | Passed |

Test cases.

In test 2 the lecture shows 10 words. Our output has 16: the 10 of the lecture with the same counts, plus `which` 4, `to` 3, `be` 2, `a` 1, `switch` 1 and `switches` 1. The independent count gives the same 16 words, so the list in the lecture is only a part of the result. In test 4 the 39 distinct words and their counts were identical for both settings. The time was 26.9 s with (1,1) and 17.5 s with (4,4) (the input file was on the Windows disk, `/mnt/c`). In other runs of the same test the times were 25.1 s and 20.0 s, so the speed-up varies; we did not measure where the time goes. In test 8 the ASCII-only rule splits words that contain other letters: `café` counts as `caf`.

## Terminal output


*Test 1 with M=2, R=2, and the files of the work directory.*

```
$ python3 wordcount.py ../data/slide_example1.txt -m 2 -r 2 -o /tmp/job
# intermediate + output files in /tmp/job
swatch  2
three   2
watch   2
watches 2
which   2
witch   1
witches 1
$ cat /tmp/job/map-0-part-0.json
[["watch", 1], ["watches", 1]]
$ cat /tmp/job/map-0-part-1.json
[["swatch", 1], ["three", 2], ["witches", 1]]
$ cat /tmp/job/map-1-part-0.json
[["watch", 1], ["watches", 1]]
$ cat /tmp/job/map-1-part-1.json
[["swatch", 1], ["which", 2], ["witch", 1]]
$ cat /tmp/job/output-0.txt
watch   2
watches 2
$ cat /tmp/job/output-1.txt
swatch  2
three   2
which   2
witch   1
witches 1
```



*Test 2 and the independent count.*

```
$ python3 wordcount.py ../data/slide_example2.txt
swiss   5
watch   4
which   4
witch   4
to  3
be  2
bitch   2
bitches 2
swatch  2
switched    2
three   2
wishes  2
a   1
switch  1
switches    1
wished  1
$ tr -cs 'a-zA-Z' '\n' < ../data/slide_example2.txt | tr A-Z a-z | grep -v '^$' | sort | uniq -c | sort -k1,1nr -k2
      5 swiss
      4 watch
      4 which
      4 witch
      3 to
      2 be
      2 bitch
      2 bitches
      2 swatch
      2 switched
      2 three
      2 wishes
      1 a
      1 switch
      1 switches
      1 wished
```



*Test 4: 50 MB of text.*

```
$ time python3 wordcount.py big.txt -m 1 -r 1 -o /tmp/big11 > out11.txt

real    0m26.915s
user    0m21.767s
sys 0m3.303s
$ time python3 wordcount.py big.txt -m 4 -r 4 -o /tmp/big44 > out44.txt

real    0m17.460s
user    0m50.052s
sys 0m5.710s
$ tr -cs 'a-zA-Z' '\n' < big.txt | tr A-Z a-z | grep -v '^$' | sort | uniq -c | awk '{print $2"\t"$1}' | sort > ref.txt
$ sort out11.txt | diff - ref.txt && echo 'm1r1: identical to tr|sort|uniq -c'
m1r1: identical to tr|sort|uniq -c
$ sort out44.txt | diff - ref.txt && echo 'm4r4: identical to tr|sort|uniq -c'
m4r4: identical to tr|sort|uniq -c
```



*Tests 6 and 7.*

```
$ python3 wordcount.py ../data/slide_example2.txt -m 3 -r 2 -o /tmp/job > /dev/null
# intermediate + output files in /tmp/job
$ ls /tmp/job
map-0-part-0.json
map-0-part-1.json
map-1-part-0.json
map-1-part-1.json
map-2-part-0.json
map-2-part-1.json
output-0.txt
output-1.txt
$ cat /tmp/job/map-0-part-0.json
[["bitches", 2], ["switched", 1], ["to", 1], ["watch", 1]]

$ python3 wordcount.py ../data/slide_example2.txt -m 8 -o /tmp/reuse | head -2
swiss   5
watch   4
$ python3 wordcount.py ../data/slide_example2.txt -m 2 -o /tmp/reuse | head -2
swiss   5
watch   4
$ ls /tmp/reuse
map-0-part-0.json
map-0-part-1.json
map-1-part-0.json
map-1-part-1.json
output-0.txt
output-1.txt
```



*Test 9.*

```
$ python3 wordcount.py ../data/nope.txt; echo exit=$?
usage: wordcount.py [-h] [-m MAPPERS] [-r REDUCERS] [-o OUT] paths [paths ...]
wordcount.py: error: input path not found: ../data/nope.txt
exit=2
$ python3 wordcount.py ../data/slide_example1.txt -m 0; echo exit=$?
usage: wordcount.py [-h] [-m MAPPERS] [-r REDUCERS] [-o OUT] paths [paths ...]
wordcount.py: error: argument -m/--mappers: must be >= 1, got 0
exit=2
$ python3 wordcount.py ../data/slide_example1.txt -r 0; echo exit=$?
usage: wordcount.py [-h] [-m MAPPERS] [-r REDUCERS] [-o OUT] paths [paths ...]
wordcount.py: error: argument -r/--reducers: must be >= 1, got 0
exit=2
```


The file and directory paths of test 4 and of tests 6–7 are shortened here; the full transcript used longer temporary paths. In test 7 only the first two lines of each result are shown; the listing of the work directory shows that only the files of the second job are left.

# Limitations

- The framework runs on one machine. Workers are processes, not computers, and the “local disk” of every task is the same disk. There is no distributed file system and no data locality.

- There is no fault tolerance. If a task raises an exception, the job stops with that error; if a worker process is killed, `pool.map` may wait forever (not tested). Tasks are not restarted and slow tasks are not run twice.

- The pool starts max(M, R) worker processes, with no upper limit, so a very large `-m` or `-r` starts very many processes.

- The master reads all input lines into memory before it splits them, so the input must fit in memory.

- A word is a run of ASCII letters only; letters such as `é` split a word.

- Two jobs must not use the same work directory at the same time.

# Source Code

*Full source of `mapreduce.py`.*

```
import glob
import itertools
import json
import os
import tempfile
import zlib
from multiprocessing import Pool

def default_partitioner(key, n_reducers):
    return zlib.crc32(str(key).encode("utf-8")) % n_reducers

def _group(pairs):
    pairs = sorted(pairs, key=lambda kv: kv[0])
    for key, group in itertools.groupby(pairs, key=lambda kv: kv[0]):
        yield key, [v for _, v in group]

def _map_task(args):
    m, split, mapper, combiner, partitioner, n_reducers, workdir = args
    pairs = [kv for record in split for kv in mapper(record)]
    if combiner:
        pairs = [kv for key, values in _group(pairs) for kv in combiner(key, values)]
    buckets = [[] for _ in range(n_reducers)]
    for key, value in pairs:
        buckets[partitioner(key, n_reducers)].append((key, value))
    for r, bucket in enumerate(buckets):
        with open(os.path.join(workdir, f"map-{m}-part-{r}.json"), "w", encoding="utf-8") as f:
            json.dump(bucket, f, ensure_ascii=False)
    return len(pairs)

def _reduce_task(args):
    r, n_maps, reducer, workdir = args
    pairs = []
    for m in range(n_maps):
        with open(os.path.join(workdir, f"map-{m}-part-{r}.json"), encoding="utf-8") as f:
            pairs.extend(json.load(f))
    out = [rec for key, values in _group(pairs) for rec in reducer(key, values)]
    with open(os.path.join(workdir, f"output-{r}.txt"), "w", encoding="utf-8") as f:
        f.writelines(f"{k}\t{v}\n" for k, v in out)
    return out

def run_job(inputs, mapper, reducer, n_mappers=4, n_reducers=2, combiner=None,
            partitioner=default_partitioner, workdir=None):
    if n_mappers < 1 or n_reducers < 1:
        raise ValueError("n_mappers and n_reducers must be >= 1")
    records = list(inputs)
    workdir = workdir or tempfile.mkdtemp(prefix="mapreduce-")
    os.makedirs(workdir, exist_ok=True)
    for pattern in ("map-*-part-*.json", "output-*.txt"):
        for old in glob.glob(os.path.join(workdir, pattern)):
            os.remove(old)
    size = max(1, -(-len(records) // n_mappers))
    splits = [records[i:i + size] for i in range(0, len(records), size)] or [[]]
    with Pool(max(n_mappers, n_reducers)) as pool:
        pool.map(_map_task, [(m, s, mapper, combiner, partitioner, n_reducers, workdir)
                             for m, s in enumerate(splits)])
        outputs = pool.map(_reduce_task, [(r, len(splits), reducer, workdir) for r in range(n_reducers)])
    return [rec for out in outputs for rec in out], workdir
```

*Full source of `wordcount.py`.*

```
import argparse
import operator
import os
import re
import sys
from functools import reduce

from mapreduce import run_job

NON_LETTERS = re.compile(r"[^A-Za-z]+")

def mapper(line):
    return map(lambda w: (w.lower(), 1), filter(None, NON_LETTERS.split(line)))

def reducer(word, counts):
    yield word, reduce(operator.add, counts)

def read_lines(paths):
    for p in paths:
        files = ([os.path.join(r, f) for r, _, fs in os.walk(p) for f in fs]
                 if os.path.isdir(p) else [p])
        for fp in sorted(files):
            with open(fp, encoding="utf-8", errors="replace") as f:
                yield from f

def positive(text):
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
```

# References

[1] LearnPython.org, *Map, Filter, Reduce*. <https://www.learnpython.org/en/Map,_Filter,_Reduce>
