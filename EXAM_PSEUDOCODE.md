# Pseudocode Lõi — Ôn Thi Code Giấy (Distributed Systems)

Phiên bản **siêu gọn (Happy Path)** cho cả 6 bài lab: chỉ giữ đúng luồng lõi, lược bỏ toàn bộ kiểm tra lỗi (`if`/edge cases), SHA-256, file tạm, CLI/log.

---

## 1. Labwork 1 — TCP File Transfer

```text
FUNCTION recv_exact(sock, n):
    buf = b""
    WHILE len(buf) < n:
        buf += sock.recv(min(CHUNK, n - len(buf)))
    RETURN buf

FUNCTION pack_header(name, size):
    nb = encode_utf8(name)
    RETURN pack("!H", len(nb)) + nb + pack("!Q", size)

FUNCTION read_header(sock):
    nlen = unpack("!H", recv_exact(sock, 2))
    name = decode_utf8(recv_exact(sock, nlen))
    size = unpack("!Q", recv_exact(sock, 8))
    RETURN name, size
```

```text
FUNCTION tcp_server(port, out_dir):
    srv = socket(AF_INET, SOCK_STREAM)
    srv.bind(("", port))
    srv.listen(1)

    conn, addr = srv.accept()
    name, size = read_header(conn)

    f = open(out_dir + "/" + basename(name), "wb")
    received = 0
    WHILE received < size:
        data = conn.recv(min(CHUNK, size - received))
        f.write(data)
        received += len(data)
    f.close()

    conn.sendall(b"OK")
    conn.close()
    srv.close()

FUNCTION tcp_client(host, port, path):
    s = socket(AF_INET, SOCK_STREAM)
    s.connect((gethostbyname(host), port))

    s.sendall(pack_header(basename(path), file_size(path)))

    f = open(path, "rb")
    WHILE (chunk = f.read(CHUNK)) != b"":
        s.sendall(chunk)
    f.close()

    ack = recv_exact(s, 2)                        // "OK"
    s.close()
```

---

## 2. Labwork 2 — ONC RPC File Transfer

Server giữ 1 biến toàn cục `f` (file đang ghi):

```text
FUNCTION start_upload_1_svc(name):
    f = open(out_dir + "/" + name, "wb")
    RETURN OK

FUNCTION send_chunk_1_svc(data, len):
    fwrite(data, 1, len, f)
    RETURN OK

FUNCTION finish_upload_1_svc():
    fclose(f)
    RETURN OK
```

```text
FUNCTION rpc_server(port):
    sock = socket(AF_INET, SOCK_STREAM)
    bind(sock, INADDR_ANY, port)
    listen(sock, 8)
    xprt = svctcp_create(sock, 0, 0)
    svc_register(xprt, FILE_PROG, FILE_VERS, file_prog_1, 0)
    svc_run()

FUNCTION rpc_client(host, port, path):
    clnt = clnttcp_create(resolve(host, port), FILE_PROG, FILE_VERS, &RPC_ANYSOCK, 0, 0)

    start_upload_1(basename(path), clnt)

    f = open(path, "rb")
    WHILE (n = fread(buf, 1, CHUNK, f)) > 0:
        send_chunk_1(buf[0..n], clnt)
    fclose(f)

    finish_upload_1(clnt)
    clnt_destroy(clnt)
```

---

## 3. Labwork 3 — MPI File Transfer

Tags: `TAG_HDR=1`, `TAG_DATA=2`, `TAG_ACK=3`. Header: `{ name, size }`.

```text
FUNCTION main(argc, argv):
    MPI_Init(&argc, &argv)
    MPI_Comm_rank(MPI_COMM_WORLD, &rank)
    MPI_Comm_size(MPI_COMM_WORLD, &size)

    IF rank == 0:
        server(argv[1], size - 1)
    ELSE:
        client(rank, argv[rank + 1])

    MPI_Barrier(MPI_COMM_WORLD)
    MPI_Finalize()
```

```text
FUNCTION server(out_dir, num_clients):
    FOR i = 1 TO num_clients:
        MPI_Recv(&h, sizeof(h), MPI_BYTE, MPI_ANY_SOURCE, TAG_HDR, MPI_COMM_WORLD, &st)
        receive_file(out_dir, &h, st.MPI_SOURCE, buf)
        code = ACK_OK
        MPI_Send(&code, 1, MPI_INT, st.MPI_SOURCE, TAG_ACK, MPI_COMM_WORLD)

FUNCTION receive_file(out_dir, h, src, buf):
    f = open(out_dir + "/" + h.name, "wb")
    LOOP:
        MPI_Recv(buf, CHUNK, MPI_BYTE, src, TAG_DATA, MPI_COMM_WORLD, &st)
        MPI_Get_count(&st, MPI_BYTE, &n)
        IF n == 0: BREAK                          // gói rỗng báo hết file
        fwrite(buf, 1, n, f)
    fclose(f)

FUNCTION client(rank, path):
    h = { name: basename(path), size: file_size(path) }
    MPI_Send(&h, sizeof(h), MPI_BYTE, dest=0, TAG_HDR, MPI_COMM_WORLD)

    f = open(path, "rb")
    WHILE (n = fread(buf, 1, CHUNK, f)) > 0:
        MPI_Send(buf, n, MPI_BYTE, dest=0, TAG_DATA, MPI_COMM_WORLD)
    fclose(f)

    MPI_Send(buf, 0, MPI_BYTE, dest=0, TAG_DATA, MPI_COMM_WORLD)   // terminator
    MPI_Recv(&code, 1, MPI_INT, src=0, TAG_ACK, MPI_COMM_WORLD, IGNORE)
```

---

## 4. Labwork 4 — MapReduce Framework & Word Count

### Framework lõi
```text
FUNCTION default_partitioner(key, R):
    RETURN crc32(encode_utf8(str(key))) MOD R

FUNCTION _group(pairs):
    SORT pairs BY key
    FOR EACH key, grp IN groupby(pairs, key):
        YIELD (key, [v for (_, v) in grp])

FUNCTION _map_task(m, split, mapper, combiner, partitioner, R, workdir):
    pairs = [kv for record in split for kv in mapper(record)]
    pairs = [kv for k, vs in _group(pairs) for kv in combiner(k, vs)]

    buckets = [ [] for _ in 0..R-1 ]
    FOR (k, v) IN pairs:
        buckets[partitioner(k, R)].append((k, v))

    FOR r = 0 TO R - 1:
        WRITE json(buckets[r]) TO workdir + "/map-" + m + "-part-" + r + ".json"

FUNCTION _reduce_task(r, n_maps, reducer, workdir):
    pairs = []
    FOR m = 0 TO n_maps - 1:
        pairs.extend(READ json FROM workdir + "/map-" + m + "-part-" + r + ".json")

    out = [rec for k, vs in _group(pairs) for rec in reducer(k, vs)]
    WRITE out TO workdir + "/output-" + r + ".txt"
    RETURN out

FUNCTION run_job(inputs, mapper, reducer, M, R, combiner, partitioner):
    records = list(inputs)
    size    = ceil(len(records) / M)
    splits  = [records[i : i + size] for i in 0, size, 2*size, ...]

    WITH Pool(max(M, R)) AS pool:
        pool.map(_map_task,   [(m, splits[m], ...) for m in 0..len(splits)-1])
        // --- BARRIER ---
        outputs = pool.map(_reduce_task, [(r, len(splits), ...) for r in 0..R-1])

    RETURN flatten(outputs)
```

### Word Count lõi
```text
FUNCTION wc_mapper(line):
    FOR w IN regex_split("[^A-Za-z]+", line):
        YIELD (lower(w), 1)

FUNCTION wc_reducer(word, counts):                // dùng cho cả combiner & reducer
    YIELD (word, sum(counts))
```

---

## 5. Labwork 5 — Longest Path trên MapReduce

Dùng lại `run_job` của Lab 4 với `combiner = keep_longest` và khóa hằng `KEY = "longest"`.

```text
CONST KEY = "longest"

FUNCTION lp_mapper(line):
    path = rstrip(line, "\r\n")
    YIELD (KEY, (len(path), path))

FUNCTION keep_longest(key, values):               // dùng cho cả combiner & reducer
    best = max(n for (n, _) in values)
    FOR (n, p) IN sorted(unique((n, p) for (n, p) in values if n == best)):
        YIELD (key, (n, p))
```

---

## 6. Labwork 6 — GlusterFS

```text
// 1. Nối các node vào pool (chạy trên gluster1)
FOR i = 2 TO NUM_SERVERS:
    gluster peer probe gluster{i}

// 2. Tạo & bật volume Distributed Replicated (replica 2)
gluster volume create gv0 replica 2 transport tcp \
    gluster1:/bricks/gv0 ... glusterN:/bricks/gv0 force
gluster volume start gv0

// 3. Mount FUSE trên client
mount -t glusterfs gluster1:/gv0 /mnt/glusterfs
```

---

## 7. Bảng nhớ nhanh API lõi

| Lab | Chuỗi hàm / lệnh bắt buộc nhớ |
| :--- | :--- |
| **1 (TCP)** | `socket` → `bind` → `listen` → `accept` / `connect` → `pack_header`/`read_header` → `recv_exact`/`sendall` → `close` |
| **2 (RPC)** | `svctcp_create` → `svc_register` → `svc_run` / `clnttcp_create` → `start_upload_1` → `send_chunk_1` → `finish_upload_1` → `clnt_destroy` |
| **3 (MPI)** | `MPI_Init` → `MPI_Comm_rank` → `MPI_Comm_size` → `MPI_Send`/`MPI_Recv` (`MPI_ANY_SOURCE`) → `MPI_Get_count` → `MPI_Barrier` → `MPI_Finalize` |
| **4 (MR)** | `split` → `_map_task` (`mapper` → `combiner` → `partitioner: crc32 % R`) → **Barrier** → `_reduce_task` (`_group` → `reducer`) |
| **5 (LP)** | `KEY = "longest"`, `lp_mapper` → `(KEY, (len, path))`, `keep_longest` (combiner + reducer) giữ mọi path có `len == max` |
| **6 (GFS)** | `gluster peer probe` → `gluster volume create ... replica 2` → `gluster volume start` → `mount -t glusterfs` |
