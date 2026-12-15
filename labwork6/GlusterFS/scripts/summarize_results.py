#!/usr/bin/env python3
"""Summarize GlusterFS small-file and large-file CSV benchmark outputs."""
import argparse
import csv
import glob
import os
import statistics


def load_csvs(pattern):
    rows_by_n = {}
    for path in sorted(glob.glob(pattern)):
        with open(path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                n = int(row["servers"])
                rows_by_n.setdefault(n, []).append(row)
    return dict(sorted(rows_by_n.items()))


def mean_std(values):
    if len(values) == 1:
        return values[0], 0.0
    return statistics.mean(values), statistics.stdev(values)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results-dir", default="results")
    args = ap.parse_args()

    sf = load_csvs(os.path.join(args.results_dir, "smallfiles_*.csv"))
    lf = load_csvs(os.path.join(args.results_dir, "largefiles_*.csv"))

    print("=== Small Files (accesses/s) ===")
    sf_coords = []
    for n, rows in sf.items():
        c_m, _ = mean_std([float(r["create_ops_s"]) for r in rows])
        s_m, _ = mean_std([float(r["stat_ops_s"]) for r in rows])
        r_m, _ = mean_std([float(r["read_ops_s"]) for r in rows])
        d_m, _ = mean_std([float(r["delete_ops_s"]) for r in rows])
        o_m, o_sd = mean_std([float(r["overall_accesses_s"]) for r in rows])
        print(
            f"servers={n}: create={c_m:.2f}/s, stat={s_m:.2f}/s, "
            f"read={r_m:.2f}/s, delete={d_m:.2f}/s, "
            f"overall={o_m:.2f} +/- {o_sd:.2f} accesses/s"
        )
        sf_coords.append(f"({n},{o_m:.2f})")
    if sf_coords:
        print("pgfplots smallfiles:", " ".join(sf_coords))

    print("\n=== Large Files (read MB/s) ===")
    lf_coords = []
    for n, rows in lf.items():
        w_m, _ = mean_std([float(r["write_mb_s"]) for r in rows])
        r_m, r_sd = mean_std([float(r["read_mb_s"]) for r in rows])
        print(f"servers={n}: write={w_m:.2f} MB/s, read={r_m:.2f} +/- {r_sd:.2f} MB/s")
        lf_coords.append(f"({n},{r_m:.2f})")
    if lf_coords:
        print("pgfplots largefiles:", " ".join(lf_coords))


if __name__ == "__main__":
    main()
