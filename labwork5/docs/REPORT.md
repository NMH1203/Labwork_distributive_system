# Report: The Longest Path with MapReduce

Course: Introduction to Distributed Systems – Practical Work 5

Student name: Nguyen Minh Hoang  
Student ID: 2410315

---

# Introduction

The goal of this work is to find the longest path(s) in a set of files with a MapReduce framework. There is one input file per laptop, and each line of a file is the full path of one file or directory, as printed by `find /`. The output is the longest path; when several paths share the maximum length, all of them are printed. Our objectives are:

1.  to write the job as one mapper and one reducer;

2.  to run it on the MapReduce framework of Practical Work 4 without changing the framework;

3.  to check that the result does not depend on the number of map and reduce tasks.

## MapReduce implementation

We reuse the small framework written in Python 3 for Practical Work 4 (`mapreduce.py`). It follows the architecture of the lecture: the input is cut into at most M splits, one map task per split runs in parallel worker processes, each map task combines and partitions its pairs and writes them to local files, and after a barrier R reduce tasks sort, group and reduce them. The job only provides the functions `mapper` and `reducer`, here written with Python generators; the idea of a map step followed by a reduce step is the same as in Python’s `map()` and `functools.reduce()` \[1\].

# Overview

## Program structure

```
labwork5/
  LongestPath/
    src/longestpath.py   the job: mapper, combiner/reducer, command line
    src/gen_input.py     writes a find-like list on machines without find
    data/wsl-ubuntu.txt  find /usr /etc on WSL Ubuntu (69 907 lines)
    data/sample_tie.txt  5 hand-made paths, two of the same maximum length
    README.md            how to run
  docs/05.longest.path.tex, docs/REPORT.md
```

`longestpath.py` imports `run_job` from `labwork4/WordCount/src/mapreduce.py`, so both labs use one copy of the framework.

## Input files

On Linux or macOS an input file is made with `find / 2>/dev/null > data/<host>.txt`. For a machine without `find`, `gen_input.py` walks a directory and writes the same format. The data file of this report, `wsl-ubuntu.txt`, was made with `find /usr /etc` instead of `find /`, to keep it small (3.7 MB) and without personal paths from `/home`. A directory given on the command line is read file by file, so `longestpath.py data` reads every laptop’s file.

# Mapper and Reducer

## Mapper

The mapper gets one line. It removes only the line end, so spaces inside a path are kept, and skips empty lines. It emits one pair with a single, fixed key:
`⟨ "longest", (length, path) ⟩`
The length is the number of characters of the path (Python’s `len` of the decoded line), not the number of bytes.

*Mapper (longestpath.py).*

```
KEY = "longest"

def mapper(line):
    path = line.rstrip("\r\n")
    if path:
        yield KEY, (len(path), path)
```

## Reducer and combiner

The reducer gets all (length, path) values of the key, finds the maximum length and keeps *every* path of that length. A path that appears in the files of two laptops is listed once. The same function is used as the combiner: a map task keeps only the longest paths of its own split, so it writes a few pairs instead of one pair per line. This is correct because the longest paths overall are among the longest paths of the splits.

*Reducer, also used as combiner (longestpath.py).*

```
def keep_longest(key, values):
    best = max(n for n, _ in values)
    for n, p in sorted(set((n, p) for n, p in values if n == best)):
        yield key, (n, p)
```

## Why one key

The question has one answer for the whole input, so all candidates must meet in one reducer. With a single key the partitioner (crc32("longest") mod R) sends every pair to the same reduce task, and the other R-1 reduce tasks get no input and write empty output files. Thanks to the combiner, the one reducer receives only the longest paths of each split.

## Worked example

Figure 1 shows a run on `sample_tie.txt` (5 lines) with M=2 and R=2. The contents of the boxes are the real intermediate and output files of this run (Section 5.2).

```mermaid
flowchart LR
    S0["split 0 (3 lines)<br/>/home/a/docs/report-final.txt<br/>/home/b/docs/report-draft.txt<br/>/home/a/x.txt"] --> M0["map 0 after combine, part 1<br/>(29, /home/a/docs/report-final.txt)<br/>(29, /home/b/docs/report-draft.txt)<br/>part 0: empty"]
    S1["split 1 (2 lines)<br/>/etc/hosts<br/>/home/a/my file.txt"] --> M1["map 1 after combine, part 1<br/>(19, /home/a/my file.txt)<br/>part 0: empty"]
    M0 --> R1["reduce 1: max = 29<br/>29 /home/a/docs/report-final.txt<br/>29 /home/b/docs/report-draft.txt"]
    M1 --> R1
    M0 -.-> R0["reduce 0: no input,<br/>empty output file"]
    M1 -.-> R0
```

*Figure 1. Longest path of `sample_tie.txt`, M = 2, R = 2. The key "longest" goes to partition 1, so reduce task 1 gets all candidates; dashed arrows carry empty files. Two paths tie at 29 characters and both are printed.*

# Implementation

## Reading the input

Every file is opened with `newline="\n"`, so only a line feed ends a record. Invalid UTF-8 bytes are replaced, so one bad file name does not stop the job.

*Reading all input files (longestpath.py).*

```
def read_lines(paths):
    for p in paths:
        files = ([os.path.join(r, f) for r, _, fs in os.walk(p) for f in fs]
                 if os.path.isdir(p) else [p])
        for fp in sorted(files):
            with open(fp, encoding="utf-8", errors="replace", newline="\n") as f:
                yield from f
```

## Running the job

*Job call and output (longestpath.py, main).*

```
result, workdir = run_job(read_lines(a.paths), mapper, keep_longest, a.mappers, a.reducers,
                          combiner=keep_longest, workdir=a.out)
for _, (n, p) in sorted(result, key=lambda kv: kv[1][1]):
    print(f"{n}\t{p}")
```

The output lines are `length<TAB>path`, sorted by path.

## Usage

*Command lines (run from labwork5/LongestPath/src).*

```
find / 2>/dev/null > ../data/$(hostname).txt
python3 longestpath.py <file_or_dir>... [-m MAPPERS] [-r REDUCERS] [-o OUT]
python3 longestpath.py ../data -m 4 -r 2
```

# Testing

## Environment and method

All tests ran on one machine: Ubuntu 24.04.3 LTS on WSL2 (kernel 6.18), Python 3.12.3, 4 logical CPUs (`nproc`), 7862 MiB of memory. The result on `wsl-ubuntu.txt` was compared with an independent computation by `awk` under the locale `C.UTF-8` (character lengths). We had only one laptop, so the file of a second laptop (test 3) is a small hand-made file whose longest path is 342 characters long.

| # | Test | Expected result | Result |
|:--:|:---|:---|:---|
| 1 | `sample_tie.txt` | both paths of length 29 | Passed |
| 2 | `wsl-ubuntu.txt` (69 907 lines) | the same maximum length and number of paths as `awk` (6 paths of length 158) | Passed |
| 3 | Two files (second laptop has the longest path): two file names, the directory, reversed order | the 342-character path of the second file | Passed |
| 4 | `wsl-ubuntu.txt` together with `find /usr/share` (39 996 lines, maximum 123) | the 6 paths of length 158 | Passed |
| 5 | Both data files with (M,R) = (2,3), (4,2), (8,8), (16,1), (100,5) | same output as (1,1) | Passed |
| 6 | Blank lines, spaces in a path, non-ASCII path, the same path in two files, CRLF, no final newline, empty file, invalid UTF-8 | correct path and length, no crash | Passed |
| 7 | Missing input file, `-r 0`, no argument | error message, exit code 2 | Passed |

Test cases.

In test 6 a path with four Vietnamese letters (`/home/Hoàng/...`) has 28 characters but 34 bytes, and it ties with a 28-character ASCII path, which shows that lengths are counted in characters. A path present in two files is printed once. With CRLF line ends the carriage return is removed together with the line feed.

## Terminal output


*Test 1 with M=2, R=2, and the files of the work directory.*

```
$ python3 longestpath.py ../data/sample_tie.txt -m 2 -r 2 -o /tmp/job5
# intermediate + output files in /tmp/job5
29  /home/a/docs/report-final.txt
29  /home/b/docs/report-draft.txt
$ cat /tmp/job5/map-0-part-0.json
[]
$ cat /tmp/job5/map-0-part-1.json
[["longest", [29, "/home/a/docs/report-final.txt"]], ["longest", [29, "/home/b/docs/report-draft.txt"]]]
$ cat /tmp/job5/map-1-part-0.json
[]
$ cat /tmp/job5/map-1-part-1.json
[["longest", [19, "/home/a/my file.txt"]]]
$ cat /tmp/job5/output-0.txt
$ cat /tmp/job5/output-1.txt
longest (29, '/home/a/docs/report-final.txt')
longest (29, '/home/b/docs/report-draft.txt')
```



*Test 2 and the independent check.*

```
$ python3 longestpath.py ../data/wsl-ubuntu.txt -m 4 -r 2
158 /usr/lib/wsl/drivers/imdriver.inf_amd64_72fec7b52e0fa5bb/Packages/GenericCorePlugin/x64/Packages_GenericCorePlugin_x64_Lenovo.CertificateValidation.native.dll
158 /usr/lib/wsl/drivers/imdriver.inf_amd64_72fec7b52e0fa5bb/Packages/GenericCorePlugin/x64/Packages_GenericCorePlugin_x64_Lenovo.Modern.ImController.ImClient.dll
158 /usr/lib/wsl/drivers/imdriver.inf_amd64_72fec7b52e0fa5bb/Packages/GenericCorePlugin/x86/Packages_GenericCorePlugin_x86_Lenovo.CertificateValidation.native.dll
158 /usr/lib/wsl/drivers/imdriver.inf_amd64_72fec7b52e0fa5bb/Packages/GenericCorePlugin/x86/Packages_GenericCorePlugin_x86_Lenovo.Modern.ImController.ImClient.dll
158 /usr/lib/wsl/drivers/imdriver.inf_amd64_f7752daa67337760/Packages/GenericCorePlugin/x64/Packages_GenericCorePlugin_x64_Lenovo.Modern.ImController.ImClient.dll
158 /usr/lib/wsl/drivers/imdriver.inf_amd64_f7752daa67337760/Packages/GenericCorePlugin/x86/Packages_GenericCorePlugin_x86_Lenovo.Modern.ImController.ImClient.dll
$ LC_ALL=C.UTF-8 awk '{ print length }' ../data/wsl-ubuntu.txt | sort -n | uniq -c | tail -1
      6 158
```



*Test 3: one file per laptop (long path cut to 80 columns).*

```
$ wc -l ../data/wsl-ubuntu.txt laptops/b-second.txt
  69907 ../data/wsl-ubuntu.txt
      3 laptops/b-second.txt
  69910 total
$ python3 longestpath.py ../data/wsl-ubuntu.txt laptops/b-second.txt | cut -c1-80
342 /opt/laptop2/ddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd
$ python3 longestpath.py laptops | cut -c1-80
342 /opt/laptop2/ddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd
```



*Tests 6 and 7 (short).*

```
$ python3 longestpath.py blank.txt
5   /a/bc
$ python3 longestpath.py space.txt
29  /home/x/my long file name.txt
$ python3 longestpath.py l1.txt l2.txt
18  /same/longest/path
$ python3 longestpath.py empty.txt; echo exit=$?
exit=0
$ python3 longestpath.py ../data/nope.txt; echo exit=$?
usage: longestpath.py [-h] [-m MAPPERS] [-r REDUCERS] [-o OUT]
                      paths [paths ...]
longestpath.py: error: input path not found: ../data/nope.txt
exit=2
```


The paths of the scratch input files are shortened here; the full transcript used longer temporary paths.

# Limitations

- The framework runs on one machine with worker processes; there is no distributed file system and no fault tolerance (see Practical Work 4).

- With one key, only one reduce task does real work. This is fine here because the combiner leaves very few candidates, but the reduce phase is not parallel.

- All input lines are read into memory before the split, so a very large `find /` output needs a lot of memory.

- A file name that contains a line feed is split into two records, because `find /` prints it unescaped (`find -print0` would avoid this).

- A path that really ends with a carriage return loses it, and invalid UTF-8 bytes are printed as the replacement character.

- Only one real laptop file was used; the second “laptop” in test 3 is a hand-made file.

# Source Code

The framework `mapreduce.py` is listed in the report of Practical Work 4.

*Full source of `longestpath.py`.*

```
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "..", "..", "labwork4", "WordCount", "src"))
from mapreduce import run_job

KEY = "longest"

def mapper(line):
    path = line.rstrip("\r\n")
    if path:
        yield KEY, (len(path), path)

def keep_longest(key, values):
    best = max(n for n, _ in values)
    for n, p in sorted(set((n, p) for n, p in values if n == best)):
        yield key, (n, p)

def read_lines(paths):
    for p in paths:
        files = ([os.path.join(r, f) for r, _, fs in os.walk(p) for f in fs]
                 if os.path.isdir(p) else [p])
        for fp in sorted(files):
            with open(fp, encoding="utf-8", errors="replace", newline="\n") as f:
                yield from f

def positive(text):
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
```

*Full source of `gen_input.py`.*

```
import os
import sys

if len(sys.argv) != 3:
    sys.exit(__doc__)
root, out = sys.argv[1], sys.argv[2]
with open(out, "w", encoding="utf-8", errors="replace", newline="\n") as f:
    f.write(root + "\n")
    for r, dirs, files in os.walk(root):
        for name in dirs + files:
            f.write(os.path.join(r, name) + "\n")
```

# References

[1] LearnPython.org, *Map, Filter, Reduce*. <https://www.learnpython.org/en/Map,_Filter,_Reduce>
