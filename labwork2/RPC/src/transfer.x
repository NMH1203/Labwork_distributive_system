/* ONC RPC interface of the file service; rpcgen builds the stubs from this file. */

const CHUNK = 65536;
const MAXNAME = 255;
const MAXPATH = 4096;
const DIGEST = 64;              /* SHA-256 as hex */

struct start_args {
    string name<MAXNAME>;
    unsigned hyper size;
};

struct chunk_args {
    unsigned hyper id;
    unsigned hyper offset;
    opaque data<CHUNK>;
};

struct finish_args {
    unsigned hyper id;
    string sha256<DIGEST>;
};

struct finish_res {
    bool ok;
    string path<MAXPATH>;
};

program FILE_PROG {
    version FILE_VERS {
        unsigned hyper START_UPLOAD(start_args) = 1;    /* upload id, 0 = rejected */
        hyper SEND_CHUNK(chunk_args) = 2;               /* bytes received, -1 = rejected */
        finish_res FINISH_UPLOAD(finish_args) = 3;
    } = 1;
} = 0x20000099;
