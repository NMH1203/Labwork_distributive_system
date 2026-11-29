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
