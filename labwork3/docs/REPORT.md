# Report: MPI File Transfer

Course: Introduction to Distributed Systems – Practical Work 3

Student name: Nguyen Minh Hoang  
Student ID: 2410315

---

# Introduction

The goal of this work is to copy the TCP file transfer system of Practical Work 1 into a new directory called `MPI` and to upgrade it into a file transfer system that uses the Message Passing Interface (MPI). The program is written in C and uses the **Open MPI** implementation \[1\]. Our objectives are:

1.  to move files from client processes to a server process and verify that they arrive intact;

2.  to replace sockets, ports and connections with MPI ranks, tags and point-to-point messages;

3.  to let several clients send files to one server in the same run.

## Why Open MPI

MPI is a standard interface, and several libraries implement it. We chose Open MPI \[1\] for these reasons:

- it is open source and is packaged by Ubuntu (`openmpi-bin`, `libopenmpi-dev`), so it installs with one command on the Linux system we use;

- it provides the `mpicc` compiler wrapper and the `mpirun` launcher, so the build is a normal `make`;

- its source code, releases and documentation are published on the project website \[1\].

Compared with the sockets of Practical Work 1, MPI works at a higher level: the library starts the processes and connects them, and a message is addressed to a *rank* instead of a host and a port. The program does not open, accept or close any connection. The version used is Open MPI 4.1.6. Only point-to-point calls (`MPI_Send`, `MPI_Recv`) carry the files. A collective call such as `MPI_Bcast` does not fit, because every client sends different data to the same receiver.

# Overview

## System organization

`mpirun` starts N copies of one program. All of them belong to the default communicator `MPI_COMM_WORLD` and get a rank from 0 to N-1. The program looks at its own rank to choose its role (Figure 1):

- rank 0 is the **server**: it receives the files and stores them in an output directory;

- every rank i >= 1 is a **client**: it reads file number i of the command line and sends it to rank 0.

```mermaid
flowchart TB
    subgraph W["MPI_COMM_WORLD (mpirun -n N)"]
        C1["rank 1: client<br/>sends file_1"] --> S["rank 0: server<br/>writes out_dir/name"]
        C2["rank 2: client<br/>sends file_2"] --> S
        C3["rank N-1: client<br/>sends file_N-1"] --> S
    end
```

*Figure 1. Organization of the system: one program, N ranks, one server.*

| Role | Function | MPI calls |
|:---|:---|:---|
| All ranks | `main` | `MPI_Init, MPI_Comm_rank, MPI_Comm_size, MPI_Barrier, MPI_Finalize` |
| Server (rank 0) | `server, receive_file` | `MPI_Recv` (`MPI_ANY_SOURCE`), `MPI_Probe, MPI_Get_count, MPI_Send, MPI_Abort` |
| Client (rank >= 1) | `client` | `MPI_Send, MPI_Recv` |

Roles and the MPI calls they use.

## Program structure

```
labwork3/
  MPI/
    src/mpi_transfer.c   server and client roles
    src/sha256.h         SHA-256 helper
    tests/evil.c         test client that sends wrong messages
    Makefile             builds ./mpi_transfer (and ./evil) with mpicc
    README.md            build and run instructions
  docs/03.mpi.file.transfer.tex
```

Kept from Practical Work 1: sending the file in chunks with a header that holds the name and the size, and keeping only the base name of a received file. Removed: sockets, ports, host names and the byte-counting receive loop, because MPI delivers each message as one unit with its exact length.

# Data Transfer Functions

## Data representation

Both sides open the file in binary mode. File data is sent as `MPI_BYTE`, so MPI copies the bytes without conversion. The header is a C structure, also sent as `MPI_BYTE`; this assumes that all ranks run the same binary on the same kind of machine, which is the case in our tests.

## Transmission mode

Each MPI message is sent with a *triple* (target rank, count, datatype) and a *tag*. The tag tells the receiver what kind of message it is. The client sends a header, the data chunks, an empty chunk that ends the data and the SHA-256 digest. The server answers with one acknowledgement.

## Chunking

The client sends the file in chunks of at most 1 MiB, so a large file is never held in memory in one piece. The receiver learns the real length of each chunk from the message itself (`MPI_Get_count`); no length field is needed. An empty (0-byte) chunk marks the end of the data. An empty file sends only this chunk.

## Error recovery

MPI delivers messages reliably and, for one sender, tag and communicator, in order. On top of it the server checks:

- the file name is not empty, `.` or `..`, has no `/` and is at most 250 characters long;

- no chunk is larger than 1 MiB, and the data never exceeds the announced size;

- at the end, the size and the SHA-256 digest both match.

Data is written to a temporary `.part` file, which is renamed to the real name only after all checks pass. If a check fails, the server keeps reading that client’s chunks without writing them, up to the empty chunk, so the message stream stays in step. Then it deletes the `.part` file and sends an error code. Resuming an interrupted transfer is not supported.

# Protocol Design (MPI Service)

## Message tags

| Tag | Direction | Datatype | Content |
|:---|:---|:---|:---|
| `TAG_HDR = 1` | client -> 0 | `MPI_BYTE` | `struct header`: name (256 bytes) and size (64-bit); size -1 means the client cannot read its file and sends nothing else |
| `TAG_DATA = 2` | client -> 0 | `MPI_BYTE` | 1 byte to 1 MiB of file data; one empty chunk ends the data |
| `TAG_END = 3` | client -> 0 | `MPI_CHAR` | SHA-256 of the file, 64 hexadecimal characters and a NUL |
| `TAG_ACK = 4` | 0 -> client | `MPI_INT` | result code (Table 2) |

Messages of the MPI file service.

*Tags, result codes and header (mpi_transfer.c).*

```
#define CHUNK (1 << 20)
#define MAXNAME 255

enum { TAG_HDR = 1, TAG_DATA, TAG_END, TAG_ACK };
enum { ACK_OK = 0, ACK_BAD_NAME, ACK_NO_FILE, ACK_IO, ACK_SIZE, ACK_DIGEST };

struct header {
    char name[MAXNAME + 1];
    int64_t size;
};
```

| Code | Name           | Meaning                                     |
|:-----|:---------------|:--------------------------------------------|
| 0    | `ACK_OK`       | file verified and saved                     |
| 1    | `ACK_BAD_NAME` | invalid file name                           |
| 2    | `ACK_NO_FILE`  | the client could not read its file          |
| 3    | `ACK_IO`       | the server could not write the file         |
| 4    | `ACK_SIZE`     | wrong size, chunk too large or short header |
| 5    | `ACK_DIGEST`   | SHA-256 mismatch                            |

Result codes in `TAG_ACK`.

## Sequence of a transfer

```mermaid
sequenceDiagram
    participant C as Client (rank i)
    participant S as Server (rank 0)
    C->>S: TAG_HDR: name, size (received with MPI_ANY_SOURCE)
    loop until the whole file is sent
        C->>S: TAG_DATA: chunk (up to 1 MiB)
    end
    C->>S: TAG_DATA: empty chunk
    C->>S: TAG_END: SHA-256
    Note right of S: check size and digest, rename .part
    S->>C: TAG_ACK: result code
```

*Figure 2. Messages of one file transfer. Data messages after the header are received with source = i.*

## Several clients

The server does not know in which order the clients will be ready. It receives the next header with `MPI_ANY_SOURCE` and reads the sender’s rank from `status.MPI_SOURCE`. Then it receives the data, the empty chunk and the digest of *that* rank only. Chunks sent by other clients meanwhile wait in MPI until the server asks for them. The server handles one file at a time and stops after N-1 headers.

## States

Figure 3 shows how the server handles one header.

```mermaid
stateDiagram-v2
    [*] --> WaitHeader
    WaitHeader --> ReceiveData: file opened
    WaitHeader --> Drain: bad name / cannot open .part
    ReceiveData --> ReceiveData: chunk
    ReceiveData --> Drain: too much / too large / write error
    ReceiveData --> Check: empty chunk
    Drain --> Drain: chunk, not written
    Drain --> Check: empty chunk
    Check --> SendACK
    SendACK --> WaitHeader: next client
```

*Figure 3. Server states for one client. A header with size -1 goes straight to Send ACK with code 2, and a header shorter than 264 bytes goes straight to Send ACK with code 4. "Check" receives the digest, compares size and SHA-256 and renames or deletes the `.part` file.*

# Implementation

## Main program

Every rank runs the same `main`. Each rank checks the number of files by itself; all ranks see the same command line, so they all take the same decision and exit cleanly when it is wrong.

*Choosing the role by rank (mpi_transfer.c).*

```
MPI_Init(&argc, &argv);
MPI_Comm_rank(MPI_COMM_WORLD, &rank);
MPI_Comm_size(MPI_COMM_WORLD, &size);

if (size < 2 || argc - 2 != size - 1) {
    if (rank == 0)
        fprintf(stderr, "Usage: mpirun -n N %s <out_dir> <file_1> ... <file_{N-1}>\n"
                        "(N = number of files + 1, N >= 2)\n", argv[0]);
    MPI_Finalize();
    return 1;
}
failed = rank == 0 ? server(argv[1], size - 1) : client(rank, argv[rank + 1]);

fflush(stdout);
MPI_Barrier(MPI_COMM_WORLD);
MPI_Finalize();
return failed;
```

## Client

*Sending one file (mpi_transfer.c, client).*

```
MPI_Send(&h, sizeof h, MPI_BYTE, 0, TAG_HDR, MPI_COMM_WORLD);
if (f) {
    while (sent < h.size) {
        int64_t left = h.size - sent;
        size_t n = fread(buf, 1, left < CHUNK ? (size_t)left : CHUNK, f);
        if (n == 0)
            break;
        MPI_Send(buf, (int)n, MPI_BYTE, 0, TAG_DATA, MPI_COMM_WORLD);
        sent += (int64_t)n;
    }
    fclose(f);
    MPI_Send(buf, 0, MPI_BYTE, 0, TAG_DATA, MPI_COMM_WORLD);
    MPI_Send(digest, sizeof digest, MPI_CHAR, 0, TAG_END, MPI_COMM_WORLD);
}
free(buf);

MPI_Recv(&code, 1, MPI_INT, 0, TAG_ACK, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
printf("[rank %d] sent %s (%lld bytes) -> %s\n", rank, h.name,
       (long long)(h.size < 0 ? 0 : h.size), ack_text(code));
return code != ACK_OK;
```

## Server

The server takes headers from any rank and then serves that rank to the end:

*Server loop (mpi_transfer.c).*

```
for (i = 0; i < clients; i++) {
    MPI_Recv(&h, sizeof h, MPI_BYTE, MPI_ANY_SOURCE, TAG_HDR, MPI_COMM_WORLD, &st);
    MPI_Get_count(&st, MPI_BYTE, &n);
    code = n == (int)sizeof h ? receive_file(out_dir, &h, st.MPI_SOURCE, buf) : ACK_SIZE;
    if (code != ACK_OK) {
        fprintf(stderr, "[server] from rank %d: FAILED (%s)\n", st.MPI_SOURCE, ack_text(code));
        failed = 1;
    }
    MPI_Send(&code, 1, MPI_INT, st.MPI_SOURCE, TAG_ACK, MPI_COMM_WORLD);
}
```

Before receiving a chunk the server calls `MPI_Probe` to learn its length, so a chunk can never overflow the 1 MiB receive buffer:

*Receiving the data of one client (mpi_transfer.c, receive_file).*

```
for (;;) {
    MPI_Probe(src, TAG_DATA, MPI_COMM_WORLD, &st);
    MPI_Get_count(&st, MPI_BYTE, &n);
    if (n > CHUNK) {
        char *big = malloc((size_t)n);
        if (!big) {
            fprintf(stderr, "[server] out of memory draining rank %d\n", src);
            MPI_Abort(MPI_COMM_WORLD, 1);
        }
        MPI_Recv(big, n, MPI_BYTE, src, TAG_DATA, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
        free(big);
        if (code == ACK_OK)
            code = ACK_SIZE;
        continue;
    }
    MPI_Recv(buf, CHUNK, MPI_BYTE, src, TAG_DATA, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
    if (n == 0)
        break;
    if (n > h->size - done && code == ACK_OK)
        code = ACK_SIZE;
    if (code == ACK_OK && f && fwrite(buf, 1, (size_t)n, f) != (size_t)n)
        code = ACK_IO;
    done += n;
}
if (done != h->size && code == ACK_OK)
    code = ACK_SIZE;
MPI_Recv(want, sizeof want, MPI_CHAR, src, TAG_END, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
```

Design choices:

- only the base name is stored; names longer than 250 characters are rejected so that `<name>.part` still fits in a file name;

- the size check is written as `n > size - done`, so it cannot overflow;

- if the output directory cannot be created, the server calls `MPI_Abort`, because the clients are already waiting for an answer;

- all ranks meet at `MPI_Barrier` before `MPI_Finalize`.

## Build and usage

*Command lines on Ubuntu (run from labwork3/MPI).*

```
sudo apt install build-essential openmpi-bin libopenmpi-dev
make

mpirun -n N ./mpi_transfer <out_dir> <file_1> ... <file_{N-1}>
```

The output directory is created if it does not exist (one level only). All tests used the option `--oversubscribe`, because some runs started more ranks than the machine has CPUs. `make evil` builds the test client of Section 6.

# Testing

## Environment and method

All tests ran on one machine: Ubuntu 24.04.3 LTS on WSL2 (kernel 6.18), 4 logical CPUs (`nproc`), 7862 MiB of memory, GCC 13.3.0 and Open MPI 4.1.6. All ranks therefore ran on the same host; a run across several machines was **not** tested. The program compiled with `-Wall -Wextra` without warnings. Received files were compared byte by byte with `cmp`. For tests 11–14 the test client `tests/evil.c` takes the place of a client and sends wrong messages on purpose. It was started next to the server, from a sub-folder, with `mpirun --oversubscribe -n 1 ../mpi_transfer out ../dummy : -n 1 ../evil <case>`.

| # | Test | Expected result | Result |
|:--:|:---|:---|:---|
| 1 | Small text file (24 bytes), 2 ranks | identical file | Passed |
| 2 | Empty file | empty file created | Passed |
| 3 | 1 MiB -1, 1 MiB, 1 MiB +1 and 2 MiB, 5 ranks | identical files | Passed |
| 4 | 200 MB random file | identical file | Passed (9.6 s) |
| 5 | Name with spaces, absolute path, path with directories | only base names saved | Passed |
| 6 | 8 ranks, 7 files (one of 50 MB), repeated 4 times | all identical | Passed |
| 7 | One client’s file does not exist | that client gets code 2, others saved, exit code 1 | Passed |
| 8 | Wrong number of files (3 variants) | usage message, exit code 1 | Passed |
| 9 | Output directory missing / is a file / read-only / under `/proc` | created / code 3 / code 3 / abort; no hang | Passed |
| 10 | Two clients send files with the same base name | both get code 0; one copy is kept | see text |
| 11 | Names `..`, `.`, empty, `../escape.txt`, 251 characters, 256 bytes without NUL | code 1, no file written | Passed |
| 12 | More data than announced (1 and 2 chunks), early end, 10-byte header | code 4, no hang | Passed |
| 13 | One chunk of 2 MiB | code 4, no crash | Passed |
| 14 | Wrong SHA-256 digest | code 5, no file saved | Passed |

Test cases.

The sizes in test 3 are around the chunk size. Test 4 took 9.6 s including the start of `mpirun`, about 19.8 MiB/s; all ranks were on one machine, so this number does not show network speed. In test 10 both clients got code 0, and the file that arrived last replaced the first one. Which one survives depends on timing. In tests 11–14 no `.part` file was left and no file appeared outside the output directory.

## Terminal output

When a rank exits with a non-zero code, `mpirun` prints a framed notice; it is replaced below by `(OpenMPI notice omitted)`. Lines from different ranks can appear in any order.


*Tests 1 and 2.*

```
$ mpirun --oversubscribe -n 2 ./mpi_transfer r2 small.txt
[rank 1] sent small.txt (24 bytes) -> OK
[server] from rank 1: small.txt (24 bytes) sha256=e38d1511a0a1b783fade6019428dd679e109b2cd1f0cae0a595d3891daae06b6

$ mpirun --oversubscribe -n 2 ./mpi_transfer r3 empty.bin
[server] from rank 1: empty.bin (0 bytes) sha256=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
[rank 1] sent empty.bin (0 bytes) -> OK
```



*Test 3: sizes around the 1 MiB chunk.*

```
$ mpirun --oversubscribe -n 5 ./mpi_transfer r4 m1.bin m0.bin p1.bin m2.bin
[server] from rank 2: m0.bin (1048576 bytes) sha256=731ece080ba7e7c018732cacd6cffd17b4887b14b0256629b54b679f979d49a7
[rank 2] sent m0.bin (1048576 bytes) -> OK
[server] from rank 1: m1.bin (1048575 bytes) sha256=8d581d11939a3b524201b9f7e9a06f34be3f7f2a776ab8b07fd95a759a3cfb80
[rank 1] sent m1.bin (1048575 bytes) -> OK
[server] from rank 3: p1.bin (1048577 bytes) sha256=d79664d76d5f02d75166adf272ab6c3d1e73ac692c9ecb2855347a58d3ae8688
[rank 3] sent p1.bin (1048577 bytes) -> OK
[server] from rank 4: m2.bin (2097152 bytes) sha256=ce86d495996e99ac685ea8c436b237194825da2b3fa911ab21d707296207a10a
[rank 4] sent m2.bin (2097152 bytes) -> OK
```



*Test 5: only base names are stored.*

```
$ mpirun --oversubscribe -n 4 ./mpi_transfer r6 "my file name.txt" /tmp/lab3test/sub/dir/abs.txt sub/dir/rel.txt
[server] from rank 2: abs.txt (4 bytes) sha256=dae00478f0c0251654a6fddfaebb26c12136cb630a9811d07cfe2e0f144e18c7
[server] from rank 1: my file name.txt (7 bytes) sha256=e47fbedb2823cf1ae4d4cdb8273635be2024cb870588e259c9b23d76ae49d484
[rank 1] sent my file name.txt (7 bytes) -> OK
[rank 2] sent abs.txt (4 bytes) -> OK
[server] from rank 3: rel.txt (4 bytes) sha256=877730ba5fd0839581c610bb09134f29ccec77201813e686dfe2c5bccfce33af
[rank 3] sent rel.txt (4 bytes) -> OK

$ ls r6
abs.txt
my file name.txt
rel.txt
```



*Test 6: seven clients at the same time.*

```
$ mpirun --oversubscribe -n 8 ./mpi_transfer r7 c1.bin c2.bin c3.bin c4.bin c5.bin c6.bin c7.bin
[server] from rank 2: c2.bin (246914 bytes) sha256=9e6faaa2533d9ef957feeaaacd6a3bca739fad6742c0e2c150d166f59f619978
[rank 2] sent c2.bin (246914 bytes) -> OK
[server] from rank 1: c1.bin (123457 bytes) sha256=a8c205286b6e1c4f184c557822b39fce7ae7255d24bbc1d80fa9d374680ecdc0
[rank 1] sent c1.bin (123457 bytes) -> OK
[server] from rank 3: c3.bin (370371 bytes) sha256=ea2b3b342eb7eefed6416f0dae86c74e680500150f3d97d54e86e15499e9ab03
[rank 3] sent c3.bin (370371 bytes) -> OK
[server] from rank 4: c4.bin (493828 bytes) sha256=1eb3ef5a38308346f9137ec0a724d5264ec936284c494f6de7c05a19765a57f5
[rank 4] sent c4.bin (493828 bytes) -> OK
[server] from rank 5: c5.bin (617285 bytes) sha256=a5495e0121cfb6780791bfb227351bdc81b5d0554422b08b88a976e51034ea46
[rank 5] sent c5.bin (617285 bytes) -> OK
[server] from rank 6: c6.bin (740742 bytes) sha256=057ec4f5e1b48e2908d18fb020be9d1cc6e9f430a80ffa7b701013a33149f81b
[rank 6] sent c6.bin (740742 bytes) -> OK
[server] from rank 7: c7.bin (50000000 bytes) sha256=fddde9a6a548448fd4434702dedc09c4465e19c8ccd07d3386644ccc8edd5a76
[rank 7] sent c7.bin (50000000 bytes) -> OK
```



*Tests 7 and 8: error cases.*

```
$ mpirun --oversubscribe -n 4 ./mpi_transfer r8 small.txt nosuchfile.bin m1.bin
[rank 2] cannot read nosuchfile.bin
[server] from rank 2: FAILED (client could not read file)
[rank 2] sent nosuchfile.bin (0 bytes) -> client could not read file
[server] from rank 1: small.txt (24 bytes) sha256=e38d1511a0a1b783fade6019428dd679e109b2cd1f0cae0a595d3891daae06b6
[rank 1] sent small.txt (24 bytes) -> OK
[server] from rank 3: m1.bin (1048575 bytes) sha256=8d581d11939a3b524201b9f7e9a06f34be3f7f2a776ab8b07fd95a759a3cfb80
[rank 3] sent m1.bin (1048575 bytes) -> OK
(OpenMPI notice omitted)

$ mpirun --oversubscribe -n 3 ./mpi_transfer r9 small.txt
Usage: mpirun -n N ./mpi_transfer <out_dir> <file_1> ... <file_{N-1}>
(N = number of files + 1, N >= 2)
(OpenMPI notice omitted)
```



*Tests 11, 12 and 14: wrong messages from the test program.*

```
$ mpirun --oversubscribe -n 1 ../mpi_transfer out ../dummy : -n 1 ../evil escape
[server] from rank 1: FAILED (bad file name)
[evil escape] ACK=1
(OpenMPI notice omitted)

$ mpirun --oversubscribe -n 1 ../mpi_transfer out ../dummy : -n 1 ../evil smallsize2
[server] from rank 1: FAILED (size mismatch)
[evil smallsize2] ACK=4
(OpenMPI notice omitted)

$ mpirun --oversubscribe -n 1 ../mpi_transfer out ../dummy : -n 1 ../evil digest
[server] from rank 1: FAILED (SHA-256 mismatch)
[evil digest] ACK=5
(OpenMPI notice omitted)

$ find . | sort
.
./out
```


# Limitations

- The set of processes is fixed when `mpirun` starts: each client sends exactly one file, and the server stops after N-1 files. It is not a server that waits for new clients.

- A file with the same name in the output directory is overwritten, also when two clients send the same base name in one run.

- The server receives one file at a time; other clients wait.

- The protocol trusts the clients to end their data with an empty chunk. A client that never sends it blocks the server.

- A chunk larger than 1 MiB is read into a temporary buffer of its own size before it is rejected, so a very large wrong chunk uses a lot of memory.

- A header or digest message longer than expected stops the whole job (`MPI_ERR_TRUNCATE`); data sent after a too short header is not read.

- The header is a C structure sent as raw bytes, so all ranks must use the same binary format. Only runs on one machine were tested.

- No authentication or encryption, and no resume of interrupted transfers.

# Source Code

*Full source of `mpi_transfer.c`.*

```
#include <errno.h>
#include <limits.h>
#include <mpi.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#include "sha256.h"

#define CHUNK (1 << 20)
#define MAXNAME 255

enum { TAG_HDR = 1, TAG_DATA, TAG_END, TAG_ACK };
enum { ACK_OK = 0, ACK_BAD_NAME, ACK_NO_FILE, ACK_IO, ACK_SIZE, ACK_DIGEST };

struct header {
    char name[MAXNAME + 1];
    int64_t size;
};

static const char *ack_text(int code)
{
    static const char *t[] = {"OK", "bad file name", "client could not read file",
                              "server I/O error", "size mismatch", "SHA-256 mismatch"};
    return code >= 0 && code <= ACK_DIGEST ? t[code] : "unknown error";
}

static int valid_name(const char *name)
{
    return name[0] && strlen(name) <= MAXNAME - 5 && strcmp(name, ".") && strcmp(name, "..") &&
           !strchr(name, '/');
}

static int receive_file(const char *out_dir, struct header *h, int src, char *buf)
{
    char part[PATH_MAX], final[PATH_MAX], want[65], got[65];
    int64_t done = 0;
    int code = ACK_OK, n;
    FILE *f = NULL;
    MPI_Status st;

    if (h->size < 0)
        return ACK_NO_FILE;
    h->name[MAXNAME] = '\0';
    if (!valid_name(h->name))
        code = ACK_BAD_NAME;
    else if (snprintf(final, sizeof final, "%s/%s", out_dir, h->name) >= (int)sizeof final ||
             snprintf(part, sizeof part, "%s.part", final) >= (int)sizeof part ||
             !(f = fopen(part, "wb")))
        code = ACK_IO;

    for (;;) {
        MPI_Probe(src, TAG_DATA, MPI_COMM_WORLD, &st);
        MPI_Get_count(&st, MPI_BYTE, &n);
        if (n > CHUNK) {
            char *big = malloc((size_t)n);
            if (!big) {
                fprintf(stderr, "[server] out of memory draining rank %d\n", src);
                MPI_Abort(MPI_COMM_WORLD, 1);
            }
            MPI_Recv(big, n, MPI_BYTE, src, TAG_DATA, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
            free(big);
            if (code == ACK_OK)
                code = ACK_SIZE;
            continue;
        }
        MPI_Recv(buf, CHUNK, MPI_BYTE, src, TAG_DATA, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
        if (n == 0)
            break;
        if (n > h->size - done && code == ACK_OK)
            code = ACK_SIZE;
        if (code == ACK_OK && f && fwrite(buf, 1, (size_t)n, f) != (size_t)n)
            code = ACK_IO;
        done += n;
    }
    if (done != h->size && code == ACK_OK)
        code = ACK_SIZE;
    MPI_Recv(want, sizeof want, MPI_CHAR, src, TAG_END, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
    want[64] = '\0';

    if (f && fclose(f) != 0 && code == ACK_OK)
        code = ACK_IO;
    if (code == ACK_OK && sha256_file(part, got) != 0)
        code = ACK_IO;
    if (code == ACK_OK && strcmp(want, got) != 0)
        code = ACK_DIGEST;
    if (code == ACK_OK && rename(part, final) != 0)
        code = ACK_IO;
    if (f && code != ACK_OK)
        remove(part);
    if (code == ACK_OK)
        printf("[server] from rank %d: %s (%lld bytes) sha256=%s\n", src, h->name,
               (long long)h->size, got);
    return code;
}

static int server(const char *out_dir, int clients)
{
    static struct header h;
    char *buf = malloc(CHUNK);
    int i, n, code, failed = 0;
    MPI_Status st;

    if (!buf || (mkdir(out_dir, 0755) != 0 && errno != EEXIST)) {
        fprintf(stderr, "[server] cannot use output directory %s\n", out_dir);
        MPI_Abort(MPI_COMM_WORLD, 1);
    }
    for (i = 0; i < clients; i++) {
        MPI_Recv(&h, sizeof h, MPI_BYTE, MPI_ANY_SOURCE, TAG_HDR, MPI_COMM_WORLD, &st);
        MPI_Get_count(&st, MPI_BYTE, &n);
        code = n == (int)sizeof h ? receive_file(out_dir, &h, st.MPI_SOURCE, buf) : ACK_SIZE;
        if (code != ACK_OK) {
            fprintf(stderr, "[server] from rank %d: FAILED (%s)\n", st.MPI_SOURCE, ack_text(code));
            failed = 1;
        }
        MPI_Send(&code, 1, MPI_INT, st.MPI_SOURCE, TAG_ACK, MPI_COMM_WORLD);
    }
    free(buf);
    return failed;
}

static int client(int rank, const char *path)
{
    static struct header h;
    char digest[65] = {0};
    const char *slash = strrchr(path, '/');
    const char *name = slash ? slash + 1 : path;
    char *buf = NULL;
    struct stat st;
    FILE *f = NULL;
    int64_t sent = 0;
    int code;

    snprintf(h.name, sizeof h.name, "%s", name);
    h.size = -1;
    if (stat(path, &st) == 0 && S_ISREG(st.st_mode) && (buf = malloc(CHUNK)) &&
        sha256_file(path, digest) == 0 && (f = fopen(path, "rb")))
        h.size = (int64_t)st.st_size;
    else
        fprintf(stderr, "[rank %d] cannot read %s\n", rank, path);

    MPI_Send(&h, sizeof h, MPI_BYTE, 0, TAG_HDR, MPI_COMM_WORLD);
    if (f) {
        while (sent < h.size) {
            int64_t left = h.size - sent;
            size_t n = fread(buf, 1, left < CHUNK ? (size_t)left : CHUNK, f);
            if (n == 0)
                break;
            MPI_Send(buf, (int)n, MPI_BYTE, 0, TAG_DATA, MPI_COMM_WORLD);
            sent += (int64_t)n;
        }
        fclose(f);
        MPI_Send(buf, 0, MPI_BYTE, 0, TAG_DATA, MPI_COMM_WORLD);
        MPI_Send(digest, sizeof digest, MPI_CHAR, 0, TAG_END, MPI_COMM_WORLD);
    }
    free(buf);

    MPI_Recv(&code, 1, MPI_INT, 0, TAG_ACK, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
    printf("[rank %d] sent %s (%lld bytes) -> %s\n", rank, h.name,
           (long long)(h.size < 0 ? 0 : h.size), ack_text(code));
    return code != ACK_OK;
}

int main(int argc, char **argv)
{
    int rank, size, failed;

    MPI_Init(&argc, &argv);
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);

    if (size < 2 || argc - 2 != size - 1) {
        if (rank == 0)
            fprintf(stderr, "Usage: mpirun -n N %s <out_dir> <file_1> ... <file_{N-1}>\n"
                            "(N = number of files + 1, N >= 2)\n", argv[0]);
        MPI_Finalize();
        return 1;
    }
    failed = rank == 0 ? server(argv[1], size - 1) : client(rank, argv[rank + 1]);

    fflush(stdout);
    MPI_Barrier(MPI_COMM_WORLD);
    MPI_Finalize();
    return failed;
}
```

*Full source of `sha256.h`.*

```
#ifndef SHA256_H
#define SHA256_H

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define ROR(x, n) (((x) >> (n)) | ((x) << (32 - (n))))

static void sha256_block(uint32_t h[8], const unsigned char *p)
{
    static const uint32_t k[64] = {
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
        0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
        0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
        0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
        0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
        0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
        0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};
    uint32_t w[64], v[8];
    int i;

    for (i = 0; i < 16; i++)
        w[i] = (uint32_t)p[4 * i] << 24 | (uint32_t)p[4 * i + 1] << 16 |
               (uint32_t)p[4 * i + 2] << 8 | p[4 * i + 3];
    for (; i < 64; i++)
        w[i] = w[i - 16] + w[i - 7] +
               (ROR(w[i - 15], 7) ^ ROR(w[i - 15], 18) ^ (w[i - 15] >> 3)) +
               (ROR(w[i - 2], 17) ^ ROR(w[i - 2], 19) ^ (w[i - 2] >> 10));
    memcpy(v, h, sizeof v);
    for (i = 0; i < 64; i++) {
        uint32_t t1 = v[7] + (ROR(v[4], 6) ^ ROR(v[4], 11) ^ ROR(v[4], 25)) +
                      ((v[4] & v[5]) ^ (~v[4] & v[6])) + k[i] + w[i];
        uint32_t t2 = (ROR(v[0], 2) ^ ROR(v[0], 13) ^ ROR(v[0], 22)) +
                      ((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
        memmove(v + 1, v, 7 * sizeof v[0]);
        v[4] += t1;
        v[0] = t1 + t2;
    }
    for (i = 0; i < 8; i++)
        h[i] += v[i];
}

static int sha256_file(const char *path, char out[65])
{
    uint32_t h[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                     0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    unsigned char buf[64], tail[128] = {0};
    uint64_t total = 0;
    size_t n, len;
    int i;
    FILE *f = fopen(path, "rb");

    if (!f)
        return -1;
    while ((n = fread(buf, 1, 64, f)) == 64) {
        sha256_block(h, buf);
        total += 64;
    }
    if (ferror(f)) {
        fclose(f);
        return -1;
    }
    fclose(f);
    total += n;

    memcpy(tail, buf, n);
    tail[n] = 0x80;
    len = n < 56 ? 64 : 128;
    for (i = 0; i < 8; i++)
        tail[len - 1 - i] = (unsigned char)((total * 8) >> (8 * i));
    sha256_block(h, tail);
    if (len == 128)
        sha256_block(h, tail + 64);

    for (i = 0; i < 8; i++)
        sprintf(out + 8 * i, "%08x", (unsigned)h[i]);
    return 0;
}

#endif
```

# References

[1] The Open MPI Project, *Open MPI: Open Source High Performance Computing*. <https://www.open-mpi.org/>
