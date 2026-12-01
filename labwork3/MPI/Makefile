# Needs an MPI implementation (tested with OpenMPI 4.1.6; Ubuntu: sudo apt install build-essential openmpi-bin libopenmpi-dev).
CC     = mpicc
CFLAGS = -Wall -Wextra -O2

all: mpi_transfer

mpi_transfer: src/mpi_transfer.c src/sha256.h
	$(CC) $(CFLAGS) -o $@ src/mpi_transfer.c

# test helper that sends wrong messages on purpose (see the report, Testing)
evil: tests/evil.c
	$(CC) $(CFLAGS) -o $@ tests/evil.c

clean:
	rm -f mpi_transfer evil

.PHONY: all clean
