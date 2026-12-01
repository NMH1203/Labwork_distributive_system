"""Create an input file for LongestPath: one full path per line, like `find <root>`.

For machines without `find` (e.g. Windows). On Linux/macOS simply run:
    find / 2>/dev/null > data/<hostname>.txt

Usage: python gen_input.py <root_dir> <out_file>
"""
import os
import sys

if len(sys.argv) != 3:
    sys.exit(__doc__)
root, out = sys.argv[1], sys.argv[2]
with open(out, "w", encoding="utf-8", errors="replace", newline="\n") as f:
    f.write(root + "\n")  # find prints the root itself first
    for r, dirs, files in os.walk(root):
        for name in dirs + files:
            f.write(os.path.join(r, name) + "\n")
