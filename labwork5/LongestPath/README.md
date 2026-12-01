# Longest Path (self-written mini MapReduce, Python 3)

Uses the framework of Practical Work 4 (`../../labwork4/WordCount/src/mapreduce.py`), imported through a
`sys.path` entry, so there is only one copy of it. Keep both labs in the same repo layout.

## Files
- `src/longestpath.py`: the job (mapper, combiner/reducer) and CLI.
- `src/gen_input.py`: writes a `find`-like path list on machines without `find` (e.g. Windows).
- `data/wsl-ubuntu.txt`: `find /usr /etc 2>/dev/null` on WSL Ubuntu, 69907 lines (3.7 MB).
  `/home` and the full `/` were left out to keep the file small and free of personal paths.
- `data/sample_tie.txt`: 5 hand-made paths, two of them share the maximum length (29).

## Making an input file (one per laptop)
```
find / 2>/dev/null > data/$(hostname).txt          # Linux / macOS
python src/gen_input.py C:\ data\my-windows.txt    # Windows (tested only on a small folder, not a whole drive)
```

## How it works
- **Map**: each non-empty line -> `("longest", (len(path), path))`. Only the trailing newline is removed,
  so paths with spaces are kept. Length = number of characters.
- **Combine** (in each map task): keep only the longest paths of that split, so each map task sends a
  handful of pairs instead of its whole split.
- **Partition**: one key, so all pairs go to the same reducer (`crc32("longest") % R`); other reducers get
  empty input and write an empty `output-<r>.txt`.
- **Reduce**: keep **every** path whose length equals the maximum (ties). Identical paths (e.g. the same
  `/usr/...` path in the files of several laptops) are listed once.
- Output: `length<TAB>path`, sorted by path.

## Run
```
cd src
python longestpath.py ../data/sample_tie.txt
python longestpath.py ../data -m 4 -r 2       # every file in data/ (one file per machine)
```
`-m` map tasks (default 4), `-r` reduce tasks (default 2), both must be >= 1. `-o` work dir (default: a
new temp dir); old `map-*`/`output-*` files in it are deleted when a job starts.
