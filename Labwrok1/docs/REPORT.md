# Report: TCP File Transfer (1 Server – 1 Client)

Course: Introduction to Distributed Systems – Practical Work 1

Student name: Nguyen Minh Hoang  
Student ID: 2410315

---

## 1. Introduction

The goal of this work is a command-line application that transfers a file from one client to one server over TCP/IP. The program is built with the low-level socket API only. Like FTP [1], its objectives are:

1. to move files reliably between two hosts,
2. to keep the protocol simple enough to be implemented with plain `send()` / `recv()`,
3. to hide the details of the network from the user, who only gives a host, a port and a file path.

Unlike FTP, our protocol has **one connection only** (no separate control and data connections) and **one command only** (send a file).

## 2. Overview

### 2.1 Model of the system

```
   +-----------+                                   +-----------+
   |  client   |                                   |  server   |
   |           |   one TCP connection              |           |
   | read file | ================================> | write file|
   |  (disk)   |   header + file bytes  /  "OK"    |  (disk)   |
   +-----------+ <================================ +-----------+
```

In FTP the user-PI talks to the server-PI on a control connection, while a separate data connection carries the file. Here, both roles are merged: the same TCP connection carries the header, the file data and the final acknowledgement.

### 2.2 Roles

| Role | Program | Socket functions |
|---|---|---|
| Server (passive) | `server.py` | `socket`, `setsockopt`, `bind`, `listen`, `accept`, `recv`, `send` |
| Client (active) | `client.py` | `gethostbyname`, `socket`, `connect`, `send`, `recv` |
| Shared code | `common.py` | header packing/unpacking, `recv_exact` |

### 2.3 Program structure

```
Labwrok1/
├── src/
│   ├── server.py   # listen, accept, receive file
│   ├── client.py   # connect, send file
│   └── common.py   # protocol helpers shared by both sides
└── docs/
```

Figure 1 (below) shows the order of socket calls on both sides, which is the template given in the course.

![Client/server socket call sequence](images/pratical1_2.png)

## 3. Data Transfer Functions

This section describes how data is represented, sent and checked.

### 3.1 Data representation

The file is sent as a raw **byte stream** (similar to FTP "image" / binary type). The bytes are never converted, so text files, images and archives are all transferred without change. Files are opened in binary mode (`rb` / `wb`) on both sides.

### 3.2 Transmission mode

The file is sent in **stream mode** with a known length. FTP stream mode marks the end of the file by closing the connection. We do not do that, because we still need the connection to send the acknowledgement. Instead the header tells the receiver exactly how many bytes to expect.

### 3.3 Chunking

TCP does not keep message boundaries, and a single `send()` / `recv()` may handle fewer bytes than asked. Therefore:

- the client reads the file in chunks of `CHUNK = 4096` bytes and uses `sendall()`,
- the server calls `recv()` in a loop until `size` bytes have arrived,
- the header fields are read with `recv_exact(n)`, which loops until exactly `n` bytes are received.

```python
def recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        data = sock.recv(min(CHUNK, n - len(buf)))
        if not data:
            raise ConnectionError("connection closed before all data was received")
        buf += data
    return buf
```

### 3.4 Error recovery

TCP already provides ordering and retransmission, so no checksum or resend logic is added. The application only detects:

- the peer closing the connection early (`recv()` returns empty bytes → `ConnectionError`),
- the missing acknowledgement on the client side,
- file not found / cannot connect on the client side.

Resuming an interrupted transfer (FTP restart, `REST`) is **not** supported.

## 4. Protocol Specification

### 4.1 Message format

All integers use network byte order (big-endian).

```
+-----------+------------------+-----------+-----------------------+
| name_len  | file name        | file_size | file content          |
| 2 bytes   | name_len bytes   | 8 bytes   | file_size bytes       |
| (uint16)  | (UTF-8)          | (uint64)  | (raw)                 |
+-----------+------------------+-----------+-----------------------+
|<----------------- header ---------------->|<------- body ------->|
```

Python `struct` formats: `"!H"` for the name length, `"!Q"` for the size.

```python
def pack_header(name, size):
    nb = name.encode("utf-8")
    return struct.pack("!H", len(nb)) + nb + struct.pack("!Q", size)
```

Acknowledgement, sent by the server after the last byte is saved:

```
+----------+
| "OK"     |   2 bytes
+----------+
```

### 4.2 Replies

FTP uses three-digit reply codes. We only need one answer, kept as small as possible:

| Reply | Meaning |
|---|---|
| `OK` | The whole file was received and saved |
| connection closed without `OK` | The transfer failed |

### 4.3 State diagram

The server goes through a short sequence of states during a transfer.

```mermaid
stateDiagram-v2
    [*] --> Connected: TCP connect / accept
    Connected --> HeaderReceived: header (name, size)
    HeaderReceived --> Receiving: open output file
    Receiving --> Receiving: chunk received (received < size)
    Receiving --> Done: received == size, send "OK"
    Receiving --> Failed: connection closed early
    Done --> [*]
    Failed --> [*]
```

### 4.4 Sequence of a transfer

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    S->>S: socket, setsockopt, bind, listen
    C->>C: gethostbyname, socket
    C->>S: connect
    S->>S: accept
    C->>S: header (name_len, name, size)
    loop until size bytes sent
        C->>S: chunk (up to 4096 bytes)
    end
    S->>S: write file to output directory
    S->>C: "OK"
    C->>S: close
    S->>S: close
```

## 5. Implementation

### 5.1 Server (`server.py`)

```python
srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)   # reuse port after restart
srv.bind(("", port))
srv.listen(1)
conn, addr = srv.accept()

name, size = read_header(conn)
name = os.path.basename(name)          # never trust a path from the network
received = 0
with open(os.path.join(out_dir, name), "wb") as f:
    while received < size:
        data = conn.recv(min(CHUNK, size - received))
        if not data:
            raise ConnectionError("client disconnected early")
        f.write(data)
        received += len(data)
conn.sendall(b"OK")
```

Design choices:

- `SO_REUSEADDR` lets the server restart immediately on the same port.
- `os.path.basename()` removes any directory part of the file name, so a client cannot write outside the output directory (path traversal).
- `min(CHUNK, size - received)` makes sure the server never reads more than the announced file size.

### 5.2 Client (`client.py`)

```python
ip = socket.gethostbyname(host)
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.connect((ip, port))

s.sendall(pack_header(os.path.basename(path), size))
with open(path, "rb") as f:
    while chunk := f.read(CHUNK):
        s.sendall(chunk)

ack = recv_exact(s, 2)
print("transfer complete" if ack == b"OK" else "no confirmation")
```

### 5.3 How to run

```
# Server
python server.py <port> [output_dir]

# Client
python client.py <server_host> <port> <file_path>
```

## 6. Testing

The table lists the test cases and their results. The terminal output of each test is shown below the table.

| # | Test | Expected result | Result |
|---|---|---|---|
| 1 | Small text file (33 bytes), same machine | File identical to the original | Passed |
| 2 | Client and server on two different machines | File received, `transfer complete` | Passed |
| 3 | Large binary file (50 MB random data) | File identical (byte-for-byte) | Passed |
| 4 | Empty file (0 bytes) | Empty file created on the server | Passed |
| 5 | File name with spaces | Saved with the same name | Passed |
| 6 | Server not running | Client prints `Cannot connect`, exit code 1 | Passed |
| 7 | File does not exist | Client prints `File not found`, exit code 1 | Passed |

Integrity check:

```
# Windows
Get-FileHash file.md
# Linux
sha256sum file.md
```

### Terminal output

Tests 1 and 3–7 were run on one machine with two terminals. Each test starts a fresh server (it exits after one file); the client then sends the file.

**Test 1 – small text file**

```
Terminal 1 (server)
$ python server.py 5100 out
[server] listening on port 5100
[server] client connected: 127.0.0.1:60283
[server] receiving 'small.txt' (33 bytes)
[server] saved to out\small.txt

Terminal 2 (client)
$ python client.py localhost 5100 in/small.txt
[client] connected to 127.0.0.1:5100
[client] sent 33/33 bytes
[client] transfer complete
```

**Test 3 – large binary file (50 MB)**

```
Terminal 1 (server)
$ python server.py 5100 out
[server] listening on port 5100
[server] client connected: 127.0.0.1:60286
[server] receiving 'big.bin' (52428800 bytes)
[server] saved to out\big.bin

Terminal 2 (client)
$ python client.py localhost 5100 in/big.bin
[client] connected to 127.0.0.1:5100
[client] sent 52428800/52428800 bytes
[client] transfer complete
```

**Test 4 – empty file**

```
Terminal 1 (server)
[server] listening on port 5100
[server] client connected: 127.0.0.1:60287
[server] receiving 'empty.txt' (0 bytes)
[server] saved to out\empty.txt

Terminal 2 (client)
$ python client.py localhost 5100 in/empty.txt
[client] connected to 127.0.0.1:5100
[client] sent 0/0 bytes
[client] transfer complete
```

**Test 5 – file name with spaces**

```
Terminal 1 (server)
[server] listening on port 5100
[server] client connected: 127.0.0.1:60289
[server] receiving 'my file name.txt' (20 bytes)
[server] saved to out\my file name.txt

Terminal 2 (client)
$ python client.py localhost 5100 "in/my file name.txt"
[client] connected to 127.0.0.1:5100
[client] sent 20/20 bytes
[client] transfer complete
```

**Tests 6 and 7 – error cases (client only)**

```
$ python client.py localhost 5100 in/small.txt     # server not running
Cannot connect to localhost:5100 - [WinError 10061] No connection could be
made because the target machine actively refused it

$ python client.py localhost 5100 in/nope.txt      # file does not exist
File not found: in/nope.txt
```

## 7. Limitations

- One client and one file per server run (the server exits after the transfer).
- No authentication or encryption; the file name and content travel in clear text. Tailscale encrypts the link in our test, but the application does not.
- No resume of interrupted transfers.
- The client can only upload; downloading a file from the server is not implemented.

## 8. Source Code

The complete source code of the three files is listed below.

### server.py

```python
"""File transfer server (1 server <-> 1 client).

Usage: python server.py <port> [output_dir]
"""
import os
import socket
import sys

from common import CHUNK, read_header, recv_exact


def main():
    if len(sys.argv) < 2:
        sys.exit("Usage: python server.py <port> [output_dir]")
    port = int(sys.argv[1])
    out_dir = sys.argv[2] if len(sys.argv) > 2 else "."
    os.makedirs(out_dir, exist_ok=True)

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)          # socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)        # setsockopt()
    srv.bind(("", port))                                             # bind()
    srv.listen(1)                                                    # listen()
    print(f"[server] listening on port {port}")

    conn, addr = srv.accept()                                        # accept()
    print(f"[server] client connected: {addr[0]}:{addr[1]}")
    try:
        name, size = read_header(conn)
        name = os.path.basename(name)  # never trust a path from the network
        path = os.path.join(out_dir, name)
        print(f"[server] receiving '{name}' ({size} bytes)")
        received = 0
        with open(path, "wb") as f:
            while received < size:
                data = conn.recv(min(CHUNK, size - received))        # recv()
                if not data:
                    raise ConnectionError("client disconnected early")
                f.write(data)
                received += len(data)
        conn.sendall(b"OK")                                          # send()
        print(f"[server] saved to {path}")
    except Exception as e:
        print(f"[server] error: {e}")
    finally:
        conn.close()
        srv.close()


if __name__ == "__main__":
    main()
```

### client.py

```python
"""File transfer client.

Usage: python client.py <server_host> <port> <file_path>
"""
import os
import socket
import sys

from common import CHUNK, pack_header, recv_exact


def main():
    if len(sys.argv) != 4:
        sys.exit("Usage: python client.py <server_host> <port> <file_path>")
    host, port, path = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    if not os.path.isfile(path):
        sys.exit(f"File not found: {path}")
    size = os.path.getsize(path)

    ip = socket.gethostbyname(host)                                  # gethostbyname()
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)            # socket()
    try:
        s.connect((ip, port))                                        # connect()
    except OSError as e:
        sys.exit(f"Cannot connect to {host}:{port} - {e}")
    print(f"[client] connected to {ip}:{port}")

    s.sendall(pack_header(os.path.basename(path), size))             # send()
    sent = 0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(CHUNK)
            if not chunk:
                break
            s.sendall(chunk)                                         # send()
            sent += len(chunk)
    print(f"[client] sent {sent}/{size} bytes")
    ack = recv_exact(s, 2)                                           # recv()
    print("[client] transfer complete" if ack == b"OK" else "[client] no confirmation")
    s.close()


if __name__ == "__main__":
    main()
```

### common.py

```python
import struct

CHUNK = 4096


def recv_exact(sock, n):
    """recv() may return fewer bytes than requested; loop until n bytes arrive."""
    buf = b""
    while len(buf) < n:
        data = sock.recv(min(CHUNK, n - len(buf)))
        if not data:
            raise ConnectionError("connection closed before all data was received")
        buf += data
    return buf


def pack_header(name, size):
    nb = name.encode("utf-8")
    return struct.pack("!H", len(nb)) + nb + struct.pack("!Q", size)


def read_header(sock):
    (nlen,) = struct.unpack("!H", recv_exact(sock, 2))
    name = recv_exact(sock, nlen).decode("utf-8")
    (size,) = struct.unpack("!Q", recv_exact(sock, 8))
    return name, size
```

## 9. References

- J. Postel, J. Reynolds, *File Transfer Protocol (FTP)*, RFC 959, 1985. https://www.rfc-editor.org/info/rfc959
- Python documentation: `socket`, `struct`.
- Course slides, Introduction to Distributed Systems, USTH.
