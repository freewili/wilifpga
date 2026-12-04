/* Stream through the actual firmware decoder, with caller-selected output
 * chunk sizes and deliberate source failures. Output bytes go to stdout. */
#include <stdio.h>
#include <stdlib.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
#include "fw2_rle.h"

typedef struct { FILE *f; long budget; } source;
static bool read_exact(void *ctx, uint8_t *out, size_t n) {
    source *s = (source *)ctx;
    if (s->budget >= 0) {
        if (n > (size_t)s->budget) return false;
        s->budget -= (long)n;
    }
    return fread(out, 1, n, s->f) == n;
}
int main(int argc, char **argv) {
    if (argc != 6) return 2;
#ifdef _WIN32
    /* stdout carries the decoded bytes: no newline translation. */
    if (_setmode(_fileno(stdout), _O_BINARY) == -1) return 2;
#endif
    source src = {fopen(argv[1], "rb"), strtol(argv[5], NULL, 10)};
    if (!src.f) return 2;
    fw2_rle_decoder state;
    fw2_rle_init(&state, (uint32_t)strtoul(argv[2], NULL, 10), (uint32_t)strtoul(argv[3], NULL, 10));
    uint8_t out[4096];
    size_t cap = (size_t)strtoul(argv[4], NULL, 10);
    if (!cap || cap > sizeof(out)) return 2;
    for (;;) {
        size_t n;
        if (!fw2_rle_read(&state, read_exact, &src, out, cap, &n)) { fclose(src.f); return 1; }
        if (!n) break;
        if (fwrite(out, 1, n, stdout) != n) { fclose(src.f); return 2; }
    }
    fclose(src.f);
    return 0;
}
