# Word Count (self-written mini MapReduce, Python 3)

Python 3 standard library only. No install step.

## Files
- `src/mapreduce.py`: the framework. `run_job(inputs, mapper, reducer, n_mappers, n_reducers, combiner=None, partitioner=default_partitioner, workdir=None)` returns `(records, workdir)`.
- `src/wordcount.py`: the Word Count job (mapper, combiner, reducer) and CLI.
- `data/slide_example1.txt`, `data/slide_example2.txt`: the two examples from the lecture slides.

## How it works
1. **Split**: the master reads every input line and cuts the list into contiguous splits of ceil(n/M) lines (at most M splits, fewer for a short input); one map task per split.
2. **Map** (M tasks in a `multiprocessing.Pool`): `mapper(line)` splits the line into words, emits
   `(word.lower(), 1)` for each. A word is a run of ASCII letters `A-Z a-z`
   (`witch-bitches,` -> `witch`, `bitches`); digits, punctuation and non-ASCII letters separate words.
3. **Combine** (inside each map task): pairs are sorted and grouped by word, then summed, so a map task emits
   `(word, local_count)` once per word.
4. **Partition**: `crc32(word) % R` picks the reducer. Each map task writes R files
   `map-<m>-part-<r>.json` to the work dir (intermediate results persisted on local disk).
5. **Shuffle & sort**: reduce task r reads `map-<m>-part-r.json` of every map task m of this job, sorts by
   key and groups the values.
6. **Reduce** (R tasks): `reducer(word, counts)` = `reduce(operator.add, counts)`; writes `output-<r>.txt`.
7. The master merges the R outputs and prints `word<TAB>count`, sorted by count desc, then word.

## Run
```
cd src
python wordcount.py ../data/slide_example2.txt -m 3 -r 2
python wordcount.py ../data                    # a directory: all files inside
python wordcount.py ../data -o OUT_DIR          # write intermediate/output files to OUT_DIR
```
`-m` map tasks (default 4), `-r` reduce tasks (default 2), both must be >= 1. `-o` work dir (default: a
new temp dir, printed on stderr). At the start of a job, old `map-*-part-*.json` and `output-*.txt` files
in the work dir are deleted, so reusing a dir is safe, but do not run two jobs on the same dir at once.
On Linux use `python3`.

Example (`slide_example2.txt`):
```
swiss	5
watch	4
which	4
witch	4
to	3
be	2
...
```
