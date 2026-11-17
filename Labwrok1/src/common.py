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
