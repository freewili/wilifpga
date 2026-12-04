/* FWFPGA RLE streaming decoder, shared by host tests and MAIN firmware.
 * 0..127: token+1 literal bytes; 128..255: next byte repeated (token&127)+3.
 * No allocation, terminator or padding. Callers validate the container's
 * lengths first; read_exact must return false on a short read or I/O error.
 */
#ifndef FW2_RLE_H
#define FW2_RLE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

typedef bool (*fw2_rle_read_fn)(void *ctx, uint8_t *out, size_t len);
typedef struct {
    uint32_t stored_left, expanded_left;
    unsigned packet_left;
    uint8_t value;
    bool repeat, failed;
} fw2_rle_decoder;

static inline void fw2_rle_init(fw2_rle_decoder *s, uint32_t stored, uint32_t expanded) {
    memset(s, 0, sizeof(*s));
    s->stored_left = stored;
    s->expanded_left = expanded;
}

/* Produces up to cap bytes, including across packet boundaries. False means
 * malformed input or I/O failure; discard this call's output in that case.
 * Completion requires BOTH stored and expanded lengths to be exhausted.
 */
static inline bool fw2_rle_read(fw2_rle_decoder *s, fw2_rle_read_fn read_exact,
                               void *ctx, uint8_t *out, size_t cap, size_t *got) {
    *got = 0;
    if (s->failed || !cap) return false;
    while (*got < cap && s->expanded_left) {
        if (!s->packet_left) {
            uint8_t token;
            if (!s->stored_left || !read_exact(ctx, &token, 1)) goto fail;
            --s->stored_left;
            s->repeat = (token & 128u) != 0;
            s->packet_left = (token & 127u) + (s->repeat ? 3u : 1u);
            if (s->packet_left > s->expanded_left) goto fail;
            if (s->repeat) {
                if (!s->stored_left || !read_exact(ctx, &s->value, 1)) goto fail;
                --s->stored_left;
            } else if (s->packet_left > s->stored_left) goto fail;
        }
        size_t n = s->packet_left;
        if (n > cap - *got) n = cap - *got;
        if (s->repeat) memset(out + *got, s->value, n);
        else {
            if (!read_exact(ctx, out + *got, n)) goto fail;
            s->stored_left -= (uint32_t)n;
        }
        s->packet_left -= (unsigned)n;
        s->expanded_left -= (uint32_t)n;
        *got += n;
    }
    if (!s->expanded_left && (s->stored_left || s->packet_left)) goto fail;
    return true;
fail:
    s->failed = true;
    return false;
}
#endif
