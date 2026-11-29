# RPC File Transfer (Practical Work 2)

File transfer upgraded from TCP sockets (Labwork 1) to ONC RPC, written in C.

```text
RPC/
  src/transfer.x   RPC interface (input of rpcgen)
  src/server.c     remote procedures and server set-up
  src/client.c     reads the file, calls remote procedures
  src/sha256.h     SHA-256 helper
  Makefile         runs rpcgen and builds into build/
```

## Build and run

Linux (Ubuntu), from this folder:

```bash
sudo apt install build-essential rpcsvc-proto libtirpc-dev
make
./build/server 9000 received                  # terminal 1
./build/client localhost 9000 path/to/file    # terminal 2
```

Remote procedures: `START_UPLOAD(name, size)`, `SEND_CHUNK(id, offset, data)`, `FINISH_UPLOAD(id, sha256)`.
The server checks the offset order and the SHA-256 digest before saving the file.
`rpcbind` is not needed. The Makefile uses the system RPC library on macOS (not tested).

Report: `../docs/02.rpc.file.transfer.tex` (compile with `pdflatex`).
