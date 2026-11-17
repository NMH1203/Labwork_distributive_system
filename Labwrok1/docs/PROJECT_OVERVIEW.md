# Project Overview: 1-1 File Transfer over TCP/IP (CLI)

Course: Distributed Systems – Lab work 1

## 1. Introduction

This project implements a command-line file transfer application over TCP/IP. It is built on top of the provided chat system: the same client/server socket structure is reused, but instead of exchanging chat messages, the two sides exchange files.

## 2. Goal

Build a **1-to-1 file transfer** system with:

- **One server** – waits for a connection and receives (or serves) a file.
- **One client** – connects to the server and sends (or requests) a file.
- **Socket programming** – all communication uses the low-level socket API.
- **CLI only** – no graphical interface.

## 3. Scope

**In scope**

- A single client connected to a single server at a time.
- Transferring a file (text or binary) reliably over a TCP connection.
- Command-line arguments for host, port and file path.

**Out of scope**

- Multiple simultaneous clients.
- Encryption, authentication, resume of interrupted transfers.
- Graphical user interface.

## 4. Socket API Used

| Function | Purpose | Used by |
|---|---|---|
| `socket()` | Create a socket, a communication endpoint | Server, Client |
| `setsockopt()` | Set options on a socket (e.g. `SO_REUSEADDR` so the port can be reused right after restart) | Server |
| `bind()` | Associate the socket with a local address and port | Server |
| `gethostbyname()` | Resolve a machine name to its network address | Client |
| `listen()` | Mark the socket as passive and wait for incoming connections | Server |
| `connect()` | Establish a connection with the server | Client |
| `accept()` | Accept an incoming connection and return a new socket for it | Server |
| `send()` | Send data over the connection | Server, Client |
| `recv()` | Read data from the connection | Server, Client |

## 5. Architecture

```
        Client                                   Server
   ------------------                       ------------------
   socket()                                 socket()
   gethostbyname()                          setsockopt()
                                            bind()
                                            listen()
   connect()  ------------ TCP ----------->  accept()
   send(filename, size)  ----------------->  recv()
   send(file data) (loop)  --------------->  recv() (loop) -> write file
   close()                                  close()
```

### Server flow

1. Create a socket with `socket()`.
2. Call `setsockopt()` to allow address reuse.
3. Call `bind()` to attach it to an IP address and port.
4. Call `listen()` to start waiting for connections.
5. Call `accept()` to take the client connection.
6. Use `recv()` to read the file header (name, size) and then the file content, writing it to disk.
7. Close the connection.

### Client flow

1. Create a socket with `socket()`.
2. Resolve the server name with `gethostbyname()`.
3. Call `connect()` to reach the server.
4. Use `send()` to transmit the file header (name, size) and then the file content in chunks.
5. Close the connection.

## 6. Transfer Protocol (simple)

1. **Header** – file name and file size, sent first.
2. **Body** – raw file bytes, sent in fixed-size chunks (e.g. 1024 or 4096 bytes).
3. **End** – the receiver stops once it has received exactly `size` bytes.

Because TCP is a byte stream, `send()` and `recv()` may transfer fewer bytes than requested, so both sides must loop until all bytes are processed.

## 7. Usage (planned)

```
# Start the server
server <port> [output_dir]

# Send a file from the client
client <server_host> <port> <file_path>
```

## 8. Testing Plan

- Transfer a small text file and compare it with the original.
- Transfer a large binary file (image, archive) and verify with a checksum (e.g. `sha256sum`).
- Test an empty file and a file name with spaces.
- Test error cases: server not running, file not found, connection dropped.

## 9. Deliverables

- Server source code.
- Client source code.
- This overview and a short report with screenshots (see [docs/images/](images/)).

## 10. Risks and Challenges

- Partial `send()`/`recv()` calls on large files.
- Port still in use after restarting the server (solved by `SO_REUSEADDR`).
- Handling binary data correctly (no text-mode conversions).
