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
