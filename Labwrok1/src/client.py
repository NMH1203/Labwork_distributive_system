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
