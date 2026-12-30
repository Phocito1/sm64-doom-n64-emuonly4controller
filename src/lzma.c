/* Unpacks a raw LZMA1 stream (tools/pack.py). Written after the public LZMA specification. */
#include "game.h"

static struct { const u8 *in; u32 range, code; } rc;
static u16 probs[0x300 * 8 + 1846];

static inline u32 bit(u16 *p) {
    u32 bound = (rc.range >> 11) * *p, b;
    if (rc.code < bound) {
        rc.range = bound;
        *p += (2048 - *p) >> 5;
        b = 0;
    } else {
        rc.range -= bound;
        rc.code -= bound;
        *p -= *p >> 5;
        b = 1;
    }
    if (rc.range < 1 << 24) rc.range <<= 8, rc.code = rc.code << 8 | *rc.in++;
    return b;
}

static u32 tree(u16 *p, u32 bits) {
    u32 m = 1, i;
    for (i = 0; i < bits; i++) m = m << 1 | bit(p + m);
    return m - (1 << bits);
}

static u32 reverse(u16 *p, u32 bits) {
    u32 m = 1, v = 0, i, b;
    for (i = 0; i < bits; i++) b = bit(p + m), m = m << 1 | b, v |= b << i;
    return v;
}

/* p: choice, choice2, low[4][8], mid[4][8], high[256] */
static u32 length(u16 *p, u32 pos) {
    if (!bit(p)) return tree(p + 2 + pos * 8, 3);
    if (!bit(p + 1)) return 8 + tree(p + 34 + pos * 8, 3);
    return 16 + tree(p + 66, 8);
}

/* first byte: lc + 9 * (lp + 5 * pb), lc + lp up to 3, pb up to 2 */
void unpack(const u8 *in, u8 *out, u32 size) {
    u32 lc = *in % 9, lp = *in / 9 % 5, pb = *in / 45, n = 0, state = 0, i, len, pos;
    u32 rep[4] = { 0, 0, 0, 0 };
    u16 *isMatch = probs, *isRep = probs + 48, *isG0 = probs + 60, *isG1 = probs + 72, *isG2 = probs + 84, *isLong = probs + 96, *slots = probs + 144, *special = probs + 400, *align = probs + 528,
        *lens = probs + 544, *repLens = probs + 870, *literal = probs + 1200;

    for (i = 0; i < ARRAY_COUNT(probs); i++) probs[i] = 1024;
    rc.in = in + 6;
    rc.range = 0xFFFFFFFF;
    rc.code = in[2] << 24 | in[3] << 16 | in[4] << 8 | in[5];
    while (n < size) {
        pos = n & ((1 << pb) - 1);
        if (!bit(isMatch + state * 4 + pos)) {
            u32 m = 1, last = n ? out[n - 1] : 0;
            u16 *p = literal + 0x300 * (((n & ((1 << lp) - 1)) << lc) + (last >> (8 - lc)));
            if (state >= 7) {
                u32 match = out[n - rep[0] - 1];
                do {
                    u32 mb = match >> 7 & 1, b;
                    match <<= 1;
                    b = bit(p + ((1 + mb) << 8) + m);
                    m = m << 1 | b;
                    if (mb != b) break;
                } while (m < 0x100);
            }
            while (m < 0x100) m = m << 1 | bit(p + m);
            out[n++] = m;
            state = state < 4 ? 0 : state < 10 ? state - 3 : state - 6;
            continue;
        }
        if (!bit(isRep + state)) {
            u32 slot;
            rep[3] = rep[2], rep[2] = rep[1], rep[1] = rep[0];
            len = length(lens, pos);
            state = state < 7 ? 7 : 10;
            slot = tree(slots + (len < 3 ? len : 3) * 64, 6);
            if (slot < 4) {
                rep[0] = slot;
            } else {
                u32 bits = (slot >> 1) - 1, dist = (2 | (slot & 1)) << bits;
                if (slot < 14) {
                    dist += reverse(special + dist - slot, bits);
                } else {
                    u32 v = 0;
                    for (i = 0; i < bits - 4; i++) {
                        rc.range >>= 1;
                        v <<= 1;
                        if (rc.code >= rc.range) rc.code -= rc.range, v |= 1;
                        if (rc.range < 1 << 24) rc.range <<= 8, rc.code = rc.code << 8 | *rc.in++;
                    }
                    dist += (v << 4) + reverse(align, 4);
                }
                rep[0] = dist;
            }
        } else {
            if (!bit(isG0 + state)) {
                if (!bit(isLong + state * 4 + pos)) {
                    state = state < 7 ? 9 : 11;
                    out[n] = out[n - rep[0] - 1];
                    n++;
                    continue;
                }
            } else {
                u32 d;
                if (!bit(isG1 + state)) {
                    d = rep[1];
                } else {
                    if (!bit(isG2 + state)) d = rep[2];
                    else d = rep[3], rep[3] = rep[2];
                    rep[2] = rep[1];
                }
                rep[1] = rep[0];
                rep[0] = d;
            }
            len = length(repLens, pos);
            state = state < 7 ? 8 : 11;
        }
        for (len += 2; len && n < size; len--, n++) out[n] = out[n - rep[0] - 1];
    }
}
