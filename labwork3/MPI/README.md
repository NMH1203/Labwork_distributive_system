# MPI File Transfer

File transfer over MPI (C, OpenMPI). Rank 0 is the server and stores the files;
every other rank is a client that sends one file to rank 0.

## Build

Needs an MPI implementation, e.g. on Ubuntu:

```sh
sudo apt install build-essential openmpi-bin libopenmpi-dev
make            # builds ./mpi_transfer
make clean
```

## Run

```sh
mpirun -n N ./mpi_transfer <out_dir> <file_1> ... <file_{N-1}>
```

Rank `i` (1..N-1) sends `file_i`. The server creates the output directory if
it does not exist (one level only; the parent must exist) and keeps only the
base name of each file (at most 250 characters, so `<name>.part` still fits). If the number of files is not `N-1`,
rank 0 prints the usage and every rank exits with code 1.

Example (from the tests; `--oversubscribe` lets Open MPI start more ranks than CPUs):

```sh
mpirun --oversubscribe -n 2 ./mpi_transfer r2 small.txt
# [rank 1] sent small.txt (24 bytes) -> OK
# [server] from rank 1: small.txt (24 bytes) sha256=e38d1511a0a1b783fade6019428dd679e109b2cd1f0cae0a595d3891daae06b6
cmp small.txt r2/small.txt
```

## Test helper

`make evil` builds `tests/evil.c`, a client that sends wrong messages on purpose
(bad names, too much data, a chunk over 1 MiB, a wrong digest, a short header).
Run it next to the server from a sub-folder:

```sh
mpirun --oversubscribe -n 1 ../mpi_transfer out ../dummy : -n 1 ../evil <case>
```

`<case>` is one of `dotdot dot empty escape nonul longname smallsize smallsize2
shrink oversize digest shorthdr`; the server must answer with an error code.

## Protocol

| Tag | Direction | Payload |
|-----|-----------|---------|
| `TAG_HDR`  | client -> 0 | `struct header { char name[256]; int64_t size; }` as `MPI_BYTE`; `size = -1` means the client could not read its file and sends nothing else |
| `TAG_DATA` | client -> 0 | file data in chunks of 1 byte to 1 MiB (`MPI_BYTE`), then one empty (0-byte) chunk that ends the data; an empty file sends only that terminator |
| `TAG_END`  | client -> 0 | SHA-256 of the file, 64 hex chars + NUL |
| `TAG_ACK`  | 0 -> client | `int`: 0 = OK, otherwise an error code |

The server takes headers with `MPI_ANY_SOURCE`, then reads that client's data
with `source = status.MPI_SOURCE`; MPI keeps the order of messages from one
sender, so other clients' chunks just wait. The server uses `MPI_Probe` to
learn each chunk's size before receiving it, and on any error keeps reading
that client's chunks (without writing) until the terminator. Data is written to
`<name>.part`, checked for size and SHA-256, then renamed. On any error the
`.part` file is deleted, the client gets an error ACK, and the exit code is 1.

Report: `../docs/03.mpi.file.transfer.tex`
