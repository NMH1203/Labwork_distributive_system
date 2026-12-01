/* Malicious client for mpi_transfer tests. Run as rank 1 in an MPMD job. */
#include <mpi.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct header { char name[256]; int64_t size; };

static void data(int64_t n)
{
    char *b = calloc(1, (size_t)n ? (size_t)n : 1);
    MPI_Send(b, (int)n, MPI_BYTE, 0, 2, MPI_COMM_WORLD);
    free(b);
}

int main(int argc, char **argv)
{
    struct header h;
    char dg[65];
    const char *c = argc > 1 ? argv[1] : "";
    int code = -99;

    MPI_Init(&argc, &argv);
    memset(&h, 0, sizeof h);
    memset(dg, '0', 64); dg[64] = 0;
    h.size = 5;
    if (!strcmp(c, "dotdot")) strcpy(h.name, "..");
    else if (!strcmp(c, "dot")) strcpy(h.name, ".");
    else if (!strcmp(c, "empty")) h.name[0] = 0;
    else if (!strcmp(c, "escape")) strcpy(h.name, "../escape.txt");
    else if (!strcmp(c, "nonul")) memset(h.name, 'A', 256);
    else if (!strcmp(c, "longname")) memset(h.name, 'B', 251);
    else strcpy(h.name, "evil.bin");

    if (!strcmp(c, "shorthdr")) {
        MPI_Send(&h, 10, MPI_BYTE, 0, 1, MPI_COMM_WORLD);
    } else if (!strcmp(c, "smallsize")) {       /* declared 10, sends 100 in one chunk */
        h.size = 10; MPI_Send(&h, sizeof h, MPI_BYTE, 0, 1, MPI_COMM_WORLD);
        data(100); data(0); MPI_Send(dg, 65, MPI_CHAR, 0, 3, MPI_COMM_WORLD);
    } else if (!strcmp(c, "smallsize2")) {      /* declared 10, sends two 1 MiB chunks */
        h.size = 10; MPI_Send(&h, sizeof h, MPI_BYTE, 0, 1, MPI_COMM_WORLD);
        data(1 << 20); data(1 << 20); data(0); MPI_Send(dg, 65, MPI_CHAR, 0, 3, MPI_COMM_WORLD);
    } else if (!strcmp(c, "shrink")) {          /* declared 100, sends 50 then empty chunk */
        h.size = 100; MPI_Send(&h, sizeof h, MPI_BYTE, 0, 1, MPI_COMM_WORLD);
        data(50); data(0); MPI_Send(dg, 65, MPI_CHAR, 0, 3, MPI_COMM_WORLD);
    } else if (!strcmp(c, "oversize")) {        /* one chunk bigger than server's 1 MiB buffer */
        h.size = 2 << 20; MPI_Send(&h, sizeof h, MPI_BYTE, 0, 1, MPI_COMM_WORLD);
        data(2 << 20); data(0); MPI_Send(dg, 65, MPI_CHAR, 0, 3, MPI_COMM_WORLD);
    } else {                                    /* name cases and "digest": 5 bytes, wrong digest */
        MPI_Send(&h, sizeof h, MPI_BYTE, 0, 1, MPI_COMM_WORLD);
        data(5); data(0); MPI_Send(dg, 65, MPI_CHAR, 0, 3, MPI_COMM_WORLD);
    }
    MPI_Recv(&code, 1, MPI_INT, 0, 4, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
    printf("[evil %s] ACK=%d\n", c, code);
    fflush(stdout);
    MPI_Barrier(MPI_COMM_WORLD);
    MPI_Finalize();
    return 0;
}
