# Linux needs libtirpc (Ubuntu: sudo apt install libtirpc-dev rpcsvc-proto); macOS has RPC in libc.
CC      ?= cc
CFLAGS  += -O2 -Wall -Ibuild -Isrc
ifeq ($(shell uname -s),Linux)
TIRPC_CFLAGS ?= -I/usr/include/tirpc
TIRPC_LIBS   ?= -ltirpc
endif

all: build/server build/client

build/transfer.h: src/transfer.x
	mkdir -p build
	cp src/transfer.x build/
	cd build && rm -f transfer.h transfer_xdr.c transfer_clnt.c transfer_svc.c \
	 && rpcgen -h -o transfer.h transfer.x \
	 && rpcgen -c -o transfer_xdr.c transfer.x \
	 && rpcgen -l -o transfer_clnt.c transfer.x \
	 && rpcgen -m -o transfer_svc.c transfer.x

build/server: src/server.c src/sha256.h build/transfer.h
	$(CC) $(CFLAGS) $(TIRPC_CFLAGS) -o $@ src/server.c build/transfer_svc.c build/transfer_xdr.c $(TIRPC_LIBS)

build/client: src/client.c src/sha256.h build/transfer.h
	$(CC) $(CFLAGS) $(TIRPC_CFLAGS) -o $@ src/client.c build/transfer_clnt.c build/transfer_xdr.c $(TIRPC_LIBS)

clean:
	rm -rf build

.PHONY: all clean
