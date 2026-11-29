# Report: RPC File Transfer

Course: Introduction to Distributed Systems – Practical Work 2

Student name: Nguyen Minh Hoang  
Student ID: 2410315

---

## 1. Introduction

The goal of this work is to upgrade the TCP file transfer of Practical Work 1 into a file transfer service based on Remote Procedure Call (RPC). The system is written in C and uses **ONC RPC** (Sun RPC) [1]. The interface is described in one file, and the `rpcgen` tool [3] generates the stubs from it. The objectives are:

1. to move files from a client to a server and verify that they arrive intact,
2. to replace the hand-written binary protocol with remote procedure calls,
3. to keep the command-line usage of Practical Work 1.

The client no longer builds a binary header or counts bytes on a socket. It calls procedures on the server, and the RPC layer does the marshalling and framing.

## 2. Overview

### 2.1 Model of the system

```mermaid
flowchart LR
    C["client.c<br/>reads the file"] <--> CS["client stub<br/>(generated)"]
    CS <-- "ONC RPC: XDR over TCP" --> SS["dispatcher<br/>(generated)"]
    SS <--> S["server.c<br/>writes the file"]
```

### 2.2 Roles

| Role | Source | Main library calls |
|---|---|---|
| Server | `server.c` | `socket`, `bind`, `listen`, `svctcp_create`, `svc_register`, `svc_run` |
| Client | `client.c` | `gethostbyname`, `clnttcp_create`, `clnt_control` |
| Interface | `transfer.x` | input of `rpcgen` |
| Shared code | `sha256.h` | SHA-256 of a file, written without external libraries |

The server does not register with `rpcbind`. It binds the port given on the command line, and the client connects to that port directly.

### 2.3 Program structure

```text
labwork2/
├── RPC/
│   ├── src/
│   │   ├── transfer.x   # RPC interface
│   │   ├── server.c     # remote procedures and server set-up
│   │   ├── client.c     # reads the file, calls remote procedures
│   │   └── sha256.h     # SHA-256 helper
│   ├── Makefile         # runs rpcgen and builds into build/
│   └── README.md        # build and run instructions
└── docs/
```

`rpcgen` creates four files from `transfer.x`: a header, the XDR routines, the client stubs and the server dispatcher.

Kept from Practical Work 1: the command-line usage, the chunked sending loop, dropping the directory part of a received file name and the `gethostbyname` lookup. Removed: header packing and `recv_exact`, because the RPC library now does this work.

## 3. Data Transfer Functions

### 3.1 Data representation

Both sides open the file in binary mode. A chunk is declared as `opaque data<CHUNK>`, so XDR [2] copies the bytes without conversion. XDR adds only lengths, integers and padding. Measured with `xdr_sizeof`, the arguments of `SEND_CHUNK` encode 65,536 bytes of file data in 65,556 bytes, 20 bytes more (about 0.03 %). This does not include the RPC call header or the TCP record mark.

### 3.2 Transmission mode

The client first computes the SHA-256 digest of the file. It announces the size in `START_UPLOAD`, sends the data as a series of calls and ends with `FINISH_UPLOAD`, which carries the digest. The server keeps the state of each transfer under a random 64-bit *upload id*. All calls of one client use one TCP connection.

### 3.3 Chunking

The client sends chunks of 64 KiB, one call per chunk, so a large file is never held in memory in one piece. Each call carries the offset of its chunk and waits for the reply before the next call starts.

### 3.4 Error recovery

TCP gives ordering and retransmission. On top of it the server checks:

- the upload id is known,
- the offset equals the number of bytes already received,
- the total never exceeds the announced size,
- at the end, the size and the SHA-256 digest both match.

Data is written to a temporary `.part` file, which is renamed to the real name only after the final checks pass. If they fail, the temporary file is deleted. The client sets the call timeout to 600 seconds, because the server hashes the whole file before it answers `FINISH_UPLOAD`. Resuming an interrupted transfer is **not** supported.

## 4. Protocol Specification

### 4.1 RPC service interface

| Procedure | Arguments | Result |
|---|---|---|
| `START_UPLOAD` | name, size | upload id |
| `SEND_CHUNK` | id, offset, data | bytes received so far |
| `FINISH_UPLOAD` | id, SHA-256 (hex) | ok, path |

Interface definition (`transfer.x`):

```c
/* ONC RPC interface of the file service; rpcgen builds the stubs from this file. */

const CHUNK = 65536;
const MAXNAME = 255;
const MAXPATH = 4096;
const DIGEST = 64;              /* SHA-256 as hex */

struct start_args {
    string name<MAXNAME>;
    unsigned hyper size;
};

struct chunk_args {
    unsigned hyper id;
    unsigned hyper offset;
    opaque data<CHUNK>;
};

struct finish_args {
    unsigned hyper id;
    string sha256<DIGEST>;
};

struct finish_res {
    bool ok;
    string path<MAXPATH>;
};

program FILE_PROG {
    version FILE_VERS {
        unsigned hyper START_UPLOAD(start_args) = 1;    /* upload id, 0 = rejected */
        hyper SEND_CHUNK(chunk_args) = 2;               /* bytes received, -1 = rejected */
        finish_res FINISH_UPLOAD(finish_args) = 3;
    } = 1;
} = 0x20000099;
```

Sizes and offsets are 64-bit (`hyper`), so file sizes are not limited to 32-bit values. Files larger than 50 MiB were not tested.

### 4.2 Replies

| Procedure | Reply | Meaning |
|---|---|---|
| `START_UPLOAD` | 0 | Rejected: invalid name, no free slot or temporary file not created |
| `SEND_CHUNK` | −1 | Rejected: unknown id, wrong offset, too much data or write error |
| `FINISH_UPLOAD` | ok = true | File verified and saved |
| `FINISH_UPLOAD` | ok = false | Unknown id, wrong size or digest, or file not saved |

### 4.3 State diagram

States of one upload on the server. A rejected chunk returns −1 and leaves the upload in the same state.

```mermaid
stateDiagram-v2
    [*] --> Open: START_UPLOAD
    Open --> Open: SEND_CHUNK
    Open --> Saved: finish, all checks pass
    Open --> Failed: finish, a check fails
    Saved --> [*]
    Failed --> [*]
```

### 4.4 Sequence of a transfer

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: START_UPLOAD(name, size)
    S-->>C: upload id
    loop until the whole file is sent
        C->>S: SEND_CHUNK(id, offset, data)
        S-->>C: bytes received
    end
    C->>S: FINISH_UPLOAD(id, sha256)
    S-->>C: ok, path
```

## 5. Implementation

### 5.1 Server (`server.c`, shortened)

Chunk handler:

```c
if (!up || args->offset != up->received || len > up->size - up->received)
    return &result;                      /* result = -1 */
f = fopen(up->tmp, "ab");
if (!f)
    return &result;
written = fwrite(args->data.data_val, 1, len, f);
if (fclose(f) != 0 || written != len)
    return &result;
up->received += len;
result = (quad_t)up->received;
return &result;
```

The service is published on a socket that the program binds itself. The last argument of `svc_register` is 0, which skips `rpcbind`:

```c
xprt = svctcp_create(sock, 0, 0);
svc_register(xprt, FILE_PROG, FILE_VERS, file_prog_1, 0);
svc_run();
```

Design choices:

- Only the part of the name after the last `/` is used, and the names empty, `.` and `..` are rejected.
- The length check is written as `len > size - received`, so it cannot overflow.
- At most 16 uploads can be open at the same time.
- `SIGPIPE` is ignored, to protect the server when a client disappears.

### 5.2 Client (`client.c`, shortened, error checks removed)

```c
clnt = clnttcp_create(&addr, FILE_PROG, FILE_VERS, &sock, 0, 0);
id = start_upload_1(&start, clnt);            /* remote call */
chunk.id = finish.id = *id;

while ((n = fread(buf, 1, sizeof buf, f)) > 0) {
    chunk.offset = offset;
    chunk.data.data_len = (u_int)n;
    chunk.data.data_val = buf;
    offset = *send_chunk_1(&chunk, clnt);
}

finish.sha256 = digest;
res = finish_upload_1(&finish, clnt);
```

### 5.3 Build and run

On Ubuntu, from `labwork2/RPC`:

```bash
sudo apt install build-essential rpcsvc-proto libtirpc-dev
make

# Server (stays running until Ctrl+C)
./build/server <port> [output_dir]

# Client
./build/client <server_host> <port> <file_path>
```

## 6. Testing

### 6.1 Environment and method

All tests ran on one machine through `localhost`: Ubuntu 24.04.3 on WSL2, GCC 13.3.0. The `libtirpc` headers were unpacked into a temporary folder and given to `make` through `TIRPC_CFLAGS` and `TIRPC_LIBS`, so the installation command above was not part of the test. Our own source files compiled with `-Wall` without warnings; the code generated by `rpcgen` gave unused-variable warnings. Received files were compared byte by byte with `cmp`. Tests 7–12 call the remote procedures from a small C test program. A transfer between two machines and a run on macOS were **not** tested.

| # | Test | Expected result | Result |
|---|---|---|---|
| 1 | Small text file (33 bytes) | Identical file | Passed |
| 2 | Random files: 55, 56, 63, 64, 65, 65535, 65536, 65537 bytes, 10 and 50 MiB | Identical files | Passed |
| 3 | Empty file | Empty file created | Passed |
| 4 | File name with spaces | Same name saved | Passed |
| 5 | Server not running | `Cannot connect`, exit code 1 | Passed |
| 6 | File does not exist | `File not found`, exit code 1 | Passed |
| 7 | Wrong SHA-256 digest | ok = false, no file saved | Passed |
| 8 | Wrong offset, too much data, unknown id | Reply −1 | Passed |
| 9 | Name `../../evil.txt` | Saved inside the output directory | Passed |
| 10 | Names empty, `.`, `..`, `x/..`, `dir/` | Rejected by `START_UPLOAD` | Passed |
| 11 | Two uploads with interleaved calls | Both accepted by the digest check | Passed |
| 12 | 16 open uploads, then one more | 17th rejected | Passed |

The sizes in test 2 are around the block boundary of SHA-256 and the chunk size. Test 12 also shows a limitation: the 16 abandoned uploads left 16 `.part` files, and a normal client was then refused.

### 6.2 Terminal output

The commands were run from the `build` directory. The client rewrites its progress line during a transfer; only the last value is shown.

**Tests 1–4 – client side**

```text
$ ./client localhost 5200 ../in/small.txt
[client] upload started, 33 bytes
[client] sent 33/33 bytes
[client] transfer complete -> out/small.txt

$ ./client localhost 5200 ../in/big.bin
[client] upload started, 52428800 bytes
[client] sent 52428800/52428800 bytes
[client] transfer complete -> out/big.bin

$ ./client localhost 5200 ../in/empty.txt
[client] upload started, 0 bytes

[client] transfer complete -> out/empty.txt

$ ./client localhost 5200 "../in/my file name.txt"
[client] upload started, 20 bytes
[client] sent 20/20 bytes
[client] transfer complete -> out/my file name.txt
```

**Tests 1–4 – server side**

```text
$ ./server 5200 out
[server] RPC listening on port 5200
[server] start 'small.txt' (33 bytes)
[server] saved to out/small.txt
[server] start 'big.bin' (52428800 bytes)
[server] saved to out/big.bin
[server] start 'empty.txt' (0 bytes)
[server] saved to out/empty.txt
[server] start 'my file name.txt' (20 bytes)
[server] saved to out/my file name.txt
```

**Tests 5, 6 and 12 – error cases (client side)**

```text
$ ./client localhost 5200 ../in/small.txt      # server not running
Cannot connect to localhost:5200: RPC: Remote system error - Connection refused

$ ./client localhost 5200 ../in/nope.txt       # file does not exist
File not found: ../in/nope.txt

$ ./client localhost 5200 ../in/small.txt      # all 16 slots in use
[client] server rejected the upload
```

**Tests 7–12 – output of the test program**

```text
PASS wrong offset
PASS too much data
PASS unknown id
PASS wrong digest
PASS traversal accepted as basename
PASS names .. . empty x/.. dir/ rejected
PASS two interleaved uploads
PASS 16 open uploads accepted, 17th rejected
```

## 7. Limitations

- No authentication or encryption. The server listens on all IPv4 interfaces, so anyone who can reach the port can upload files.
- A file with the same name in the output directory is overwritten.
- An abandoned upload keeps its slot until the server restarts, and its `.part` file stays on disk. Sixteen of them block new uploads.
- The server handles one request at a time. Calls of several clients can interleave, but they do not run in parallel.
- When the server rejects an upload, the client is not told the reason.
- No resume of interrupted transfers, and upload only (no download).

## 8. Use of AI Tools

An AI assistant (Claude) wrote the C source code. It also wrote and ran the test programs and wrote this report.

## 9. Source Code

The interface file is listed in section 4.1. The other C source files are listed below.

### server.c

```c
/* RPC file transfer server (ONC RPC over TCP).
 *
 * Usage: ./server <port> [output_dir]
 */
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

#include "sha256.h"
#include "transfer.h"

/* shortcut: fixed table and abandoned uploads keep their slot until restart; add a timeout if that matters */
#define MAX_UPLOADS 16

struct upload {
    u_quad_t id; /* 0 = free slot */
    u_quad_t size, received;
    char name[MAXNAME + 1];
    char tmp[MAXPATH];
};

static struct upload uploads[MAX_UPLOADS];
static const char *out_dir = ".";

void file_prog_1(struct svc_req *, SVCXPRT *); /* dispatcher generated by rpcgen -m */

static struct upload *find_upload(u_quad_t id)
{
    int i;
    for (i = 0; id != 0 && i < MAX_UPLOADS; i++)
        if (uploads[i].id == id)
            return &uploads[i];
    return NULL;
}

/* Random, so that one client cannot easily guess the id of another. Returns 0 on failure. */
static u_quad_t new_id(void)
{
    u_quad_t id = 0;
    FILE *f = fopen("/dev/urandom", "rb");
    if (f) {
        if (fread(&id, sizeof id, 1, f) != 1)
            id = 0;
        fclose(f);
    }
    return id;
}

u_quad_t *start_upload_1_svc(start_args *args, struct svc_req *req)
{
    static u_quad_t result;
    const char *slash = strrchr(args->name, '/');
    const char *name = slash ? slash + 1 : args->name; /* never trust a path from the network */
    struct upload *up = NULL;
    u_quad_t id;
    FILE *f;
    int i;

    (void)req;
    result = 0;
    if (!*name || !strcmp(name, ".") || !strcmp(name, ".."))
        return &result;
    for (i = 0; i < MAX_UPLOADS && !up; i++)
        if (uploads[i].id == 0)
            up = &uploads[i];
    id = new_id();
    if (!up || id == 0 || find_upload(id))
        return &result;
    if (snprintf(up->tmp, sizeof up->tmp, "%s/.%016llx.part", out_dir,
                 (unsigned long long)id) >= (int)sizeof up->tmp)
        return &result;
    f = fopen(up->tmp, "wbx");
    if (!f)
        return &result;
    fclose(f);

    strcpy(up->name, name); /* XDR already limits the name to MAXNAME */
    up->size = args->size;
    up->received = 0;
    up->id = id;
    printf("[server] start '%s' (%llu bytes)\n", up->name, (unsigned long long)up->size);
    result = id;
    return &result;
}

quad_t *send_chunk_1_svc(chunk_args *args, struct svc_req *req)
{
    static quad_t result;
    struct upload *up = find_upload(args->id);
    u_int len = args->data.data_len;
    size_t written;
    FILE *f;

    (void)req;
    result = -1;
    if (!up || args->offset != up->received || len > up->size - up->received)
        return &result;
    f = fopen(up->tmp, "ab");
    if (!f)
        return &result;
    written = fwrite(args->data.data_val, 1, len, f);
    if (fclose(f) != 0 || written != len) /* a failed write is caught again by the final digest */
        return &result;
    up->received += len;
    result = (quad_t)up->received;
    return &result;
}

finish_res *finish_upload_1_svc(finish_args *args, struct svc_req *req)
{
    static finish_res result;
    static char path[MAXPATH];
    struct upload *up = find_upload(args->id);
    char digest[65];

    (void)req;
    path[0] = '\0';
    result.ok = FALSE;
    result.path = path;
    if (!up)
        return &result;

    if (up->received == up->size && sha256_file(up->tmp, digest) == 0 &&
        strcmp(digest, args->sha256) == 0 &&
        snprintf(path, sizeof path, "%s/%s", out_dir, up->name) < (int)sizeof path &&
        rename(up->tmp, path) == 0) {
        result.ok = TRUE;
        printf("[server] saved to %s\n", path);
    } else {
        remove(up->tmp);
        path[0] = '\0';
        printf("[server] '%s' FAILED\n", up->name);
    }
    up->id = 0;
    return &result;
}

int main(int argc, char **argv)
{
    struct sockaddr_in addr;
    SVCXPRT *xprt;
    char *end;
    long port;
    int sock, yes = 1;

    if (argc < 2 || argc > 3) {
        fprintf(stderr, "Usage: %s <port> [output_dir]\n", argv[0]);
        return 1;
    }
    port = strtol(argv[1], &end, 10);
    if (*end || port < 1 || port > 65535) {
        fprintf(stderr, "Invalid port: %s\n", argv[1]);
        return 1;
    }
    if (argc == 3)
        out_dir = argv[2];
    if (mkdir(out_dir, 0755) != 0 && errno != EEXIST) {
        perror(out_dir);
        return 1;
    }
    setvbuf(stdout, NULL, _IOLBF, 0);
    signal(SIGPIPE, SIG_IGN); /* a client that disappears must not kill the server */

    sock = socket(AF_INET, SOCK_STREAM, 0);
    if (sock < 0) {
        perror("socket");
        return 1;
    }
    setsockopt(sock, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof yes);
    memset(&addr, 0, sizeof addr);
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
    addr.sin_port = htons((unsigned short)port);
    if (bind(sock, (struct sockaddr *)&addr, sizeof addr) != 0 || listen(sock, 8) != 0) {
        perror("bind/listen");
        return 1;
    }

    /* protocol 0: do not register with rpcbind; the client is given the port */
    xprt = svctcp_create(sock, 0, 0);
    if (!xprt || !svc_register(xprt, FILE_PROG, FILE_VERS, file_prog_1, 0)) {
        fprintf(stderr, "[server] cannot create the RPC service\n");
        return 1;
    }
    printf("[server] RPC listening on port %ld\n", port);
    svc_run();
    fprintf(stderr, "[server] svc_run returned\n");
    return 1;
}
```

### client.c

```c
/* RPC file transfer client (ONC RPC over TCP).
 *
 * Usage: ./client <server_host> <port> <file_path>
 */
#include <netdb.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>

#include "sha256.h"
#include "transfer.h"

static void die_rpc(CLIENT *clnt, const char *what)
{
    clnt_perror(clnt, what);
    exit(1);
}

int main(int argc, char **argv)
{
    static char buf[CHUNK];
    struct sockaddr_in addr;
    struct hostent *he;
    struct stat st;
    struct timeval timeout = {600, 0}; /* the server hashes the whole file before it replies */
    start_args start;
    chunk_args chunk;
    finish_args finish;
    finish_res *res;
    u_quad_t *id, offset = 0;
    char digest[65], *end, *path, *slash;
    CLIENT *clnt;
    FILE *f;
    long port;
    size_t n;
    int sock = RPC_ANYSOCK;

    if (argc != 4) {
        fprintf(stderr, "Usage: %s <server_host> <port> <file_path>\n", argv[0]);
        return 1;
    }
    port = strtol(argv[2], &end, 10);
    if (*end || port < 1 || port > 65535) {
        fprintf(stderr, "Invalid port: %s\n", argv[2]);
        return 1;
    }
    path = argv[3];
    if (stat(path, &st) != 0 || !S_ISREG(st.st_mode) || !(f = fopen(path, "rb"))) {
        fprintf(stderr, "File not found: %s\n", path);
        return 1;
    }
    slash = strrchr(path, '/');
    start.name = slash ? slash + 1 : path;
    start.size = (u_quad_t)st.st_size;
    if (strlen(start.name) > MAXNAME || sha256_file(path, digest) != 0) {
        fprintf(stderr, "Cannot send %s\n", path);
        return 1;
    }

    he = gethostbyname(argv[1]);
    if (!he || he->h_addrtype != AF_INET) {
        fprintf(stderr, "Unknown host: %s\n", argv[1]);
        return 1;
    }
    memset(&addr, 0, sizeof addr);
    addr.sin_family = AF_INET;
    memcpy(&addr.sin_addr, he->h_addr_list[0], sizeof addr.sin_addr);
    addr.sin_port = htons((unsigned short)port); /* port given, so rpcbind is not asked */

    clnt = clnttcp_create(&addr, FILE_PROG, FILE_VERS, &sock, 0, 0);
    if (!clnt) {
        fprintf(stderr, "Cannot connect to %s:%ld", argv[1], port);
        clnt_pcreateerror("");
        return 1;
    }
    clnt_control(clnt, CLSET_TIMEOUT, (char *)&timeout);

    id = start_upload_1(&start, clnt); /* remote call */
    if (!id)
        die_rpc(clnt, "start_upload");
    if (*id == 0) {
        fprintf(stderr, "[client] server rejected the upload\n");
        return 1;
    }
    chunk.id = finish.id = *id;
    printf("[client] upload started, %llu bytes\n", (unsigned long long)start.size);

    while ((n = fread(buf, 1, sizeof buf, f)) > 0) {
        quad_t *received;
        chunk.offset = offset;
        chunk.data.data_len = (u_int)n;
        chunk.data.data_val = buf;
        received = send_chunk_1(&chunk, clnt);
        if (!received)
            die_rpc(clnt, "send_chunk");
        if (*received < 0) {
            fprintf(stderr, "\n[client] server rejected a chunk\n");
            return 1;
        }
        offset = (u_quad_t)*received;
        printf("\r[client] sent %llu/%llu bytes", (unsigned long long)offset,
               (unsigned long long)start.size);
        fflush(stdout);
    }
    if (ferror(f)) {
        fprintf(stderr, "\n[client] read error\n");
        return 1;
    }
    fclose(f);
    printf("\n");

    finish.sha256 = digest;
    res = finish_upload_1(&finish, clnt);
    if (!res)
        die_rpc(clnt, "finish_upload");
    if (!res->ok) {
        fprintf(stderr, "[client] transfer FAILED (integrity check)\n");
        return 1;
    }
    printf("[client] transfer complete -> %s\n", res->path);
    clnt_destroy(clnt);
    return 0;
}
```

### sha256.h

```c
/* SHA-256 (FIPS 180-4) of a whole file; no external crypto library needed. */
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

/* Writes 64 hex characters and a NUL into out. Returns 0, or -1 on read error. */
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

    /* padding: 0x80, zeros, then the length in bits as a big-endian 64-bit number */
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

## 10. References

- [1] R. Thurlow, *RPC: Remote Procedure Call Protocol Specification Version 2*, RFC 5531, 2009. https://www.rfc-editor.org/info/rfc5531
- [2] M. Eisler, *XDR: External Data Representation Standard*, RFC 4506, 2006. https://www.rfc-editor.org/info/rfc4506
- [3] Oracle, *ONC+ RPC Developer's Guide*, rpcgen Tutorial, Oracle Solaris 11.4, updated November 2020. https://docs.oracle.com/cd/E37838_01/html/E61058/rpcgenpguide-12915.html
- Course slides, Introduction to Distributed Systems, USTH.
