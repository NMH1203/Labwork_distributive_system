/* MPI file transfer: rank 0 receives, every other rank sends one file.
 *
 * Usage: mpirun -n N ./mpi_transfer <out_dir> <file_1> ... <file_{N-1}>
 */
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
    int64_t size; /* -1: the client could not open its file */
};

static const char *ack_text(int code)
{
    static const char *t[] = {"OK", "bad file name", "client could not read file",
                              "server I/O error", "size mismatch", "SHA-256 mismatch"};
    return code >= 0 && code <= ACK_DIGEST ? t[code] : "unknown error";
}

/* At most MAXNAME - 5 = 250 chars, leaving room for ".part" within NAME_MAX. */
static int valid_name(const char *name)
{
    return name[0] && strlen(name) <= MAXNAME - 5 && strcmp(name, ".") && strcmp(name, "..") &&
           !strchr(name, '/');
}

/* Receives one whole file from rank src (its header already read) and returns an ACK code. */
static int receive_file(const char *out_dir, struct header *h, int src, char *buf)
{
    char part[PATH_MAX], final[PATH_MAX], want[65], got[65];
    int64_t done = 0;
    int code = ACK_OK, n;
    FILE *f = NULL;
    MPI_Status st;

    if (h->size < 0)
        return ACK_NO_FILE; /* the client sends nothing after such a header */
    h->name[MAXNAME] = '\0';
    if (!valid_name(h->name))
        code = ACK_BAD_NAME;
    else if (snprintf(final, sizeof final, "%s/%s", out_dir, h->name) >= (int)sizeof final ||
             snprintf(part, sizeof part, "%s.part", final) >= (int)sizeof part ||
             !(f = fopen(part, "wb")))
        code = ACK_IO;

    /* Drain this client's chunks up to the empty terminator, even after an error, so the
     * protocol stays in step. MPI keeps messages from one source and tag in order, so other
     * clients just wait. Probing first means a chunk never overflows the receive buffer. */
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
        MPI_Abort(MPI_COMM_WORLD, 1); /* clients are already blocked waiting for an ACK */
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

    snprintf(h.name, sizeof h.name, "%s", name); /* too long a name is cut; the server checks it */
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
            if (n == 0) /* file shrank: the server sees the size mismatch */
                break;
            MPI_Send(buf, (int)n, MPI_BYTE, 0, TAG_DATA, MPI_COMM_WORLD);
            sent += (int64_t)n;
        }
        fclose(f);
        MPI_Send(buf, 0, MPI_BYTE, 0, TAG_DATA, MPI_COMM_WORLD); /* empty chunk ends the data */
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

    /* every rank sees the same argv, so all of them reach the same decision and exit cleanly */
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
