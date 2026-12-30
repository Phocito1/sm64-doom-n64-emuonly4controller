/* Stage 2: the loader, at most 1 KB at 0x801CDC00. Runs on the game thread, called from play_cutscene. From sm64-loader2/3, changed for two builds:
     -DDEVICE  the data device in port 2 sends 48 bytes per read, port 1 stays free for the player. A bad read is asked for again.
     (none)    four replay devices with ordinary controller replies, 15 bytes per read, one checksum over everything.
   Then it unpacks (MIO0, with the game's own code) and calls the program. A red screen: the data is wrong or does not come. */
typedef unsigned char u8;
typedef unsigned int u32;
typedef int s32;
#include "transfer.h"

extern u32 __osContPifRam[16];
extern void osWritebackDCacheAll(void);
extern void osInvalICache(void *p, s32 n);
extern void decompress(void *mio0, void *to);

#define header ((struct Header *) 0xA01CDB00)       /* uncached, 64 bytes; the two buffers follow */
#define buffer ((volatile u32 *) 0xA01CDB40)
void start(void);
__asm__(".section .text.start\n.globl start\nstart: .set noreorder\n lui $t0,%hi(load)\n addiu $t0,$t0,%lo(load)\n jr $t0\n nop\n.set reorder\n.previous"); /* stage 1 jumps to the uncached address */

static u32 count(void) {
    u32 c;
    __asm__ volatile("mfc0 %0,$9" : "=r"(c));
    return c;
}

static void dma(s32 way, volatile u32 *p) {
    SI[0] = (u32) p;
    SI[way] = PIF_RAM;
}

static void idle(void) {
    while (SI[6] & 3) {}
}

__attribute__((used, noreturn)) static void fail(void) {
    volatile u32 *p = (volatile u32 *) 0xA038F800;
    for (;;) {
        *p++ = 0xF801F801;
        if (p == (volatile u32 *) 0xA0400000) p = (volatile u32 *) 0xA038F800;
    }
}

#ifdef DEVICE
static void command(u32 a, u32 b, u32 c) {
    s32 i;
    idle();
    buffer[0] = a;
    buffer[1] = b;
    buffer[2] = c;
    for (i = 3; i < 15; i++) buffer[i] = -1;
    buffer[15] = 0xFFFFFF01;
    dma(SI_WRITE, buffer);
    idle();
}
#endif

__attribute__((used)) void load(void) {
    struct Header *h = header;
    u32 *d = (u32 *) h;
    u32 t = count(), bad = 0, reads = 0, i, n;

#ifdef DEVICE
    volatile u32 *b = buffer;
    u32 want = 0, row = 0;
    n = 1;
    goto seek;
    do {
        idle();
        reads++;
        dma(SI_READ, (volatile u32 *) ((u32) b ^ 0xC0)); /* 0xA01CDB40 <-> 0xA01CDB80: the next reply travels while this one is checked */
        if (block_good(b, want)) {
            for (i = 3; i < 15; i++) *d++ = b[i];
            if (!want++) {
                d = h->to;
                n = 1 + (h->size + BLOCK - 1) / BLOCK;
            }
            b = (volatile u32 *) ((u32) b ^ 0xC0);
            row = 0;
        } else {
            bad++;
            if (++row == 500) fail();                /* no device, or none that works */
        seek:
            command(SEEK, want << 16 | 0xFFFE, -1);
            dma(SI_READ, buffer);
            command(ASK_PLAYER, -1, ASK_BLOCK);
            b = buffer;
            dma(SI_READ, b);
        }
    } while (want < n);
    idle();
    if (h->magic != MAGIC) fail();
#else
    u8 *o = (u8 *) d;
    volatile u32 *b = (volatile u32 *) ((u32) __osContPifRam | 0x20000000);
    u32 sum = 0, bits;
    n = 60;
    i = 0;
    dma(SI_READ, b);
    do {
        s32 k;
        u32 w[4];
        idle();
        reads++;
        for (k = 0; k < 4; k++) {
            if (b[2 * k] != PAD_ANSWER) bad++;
            w[k] = b[2 * k + 1];
        }
        dma(SI_READ, b);                             /* b is only overwritten at the end of the transfer */
        for (k = bits = 0; k < 4; k++) {
            *o++ = w[k] >> 8;
            *o++ = w[k];
            *o++ = w[k] >> 24;
            bits = bits << 6 | (w[k] >> 16 & 63);
        }
        *o++ = bits >> 16;
        *o++ = bits >> 8;
        *o++ = bits;
        i += 15;
        if (i == 60) {                               /* check the header before it is used */
            for (k = bits = 0; k < 12; k++) bits += d[k];
            if (h->magic != MAGIC || bits != h->headSum) fail();
            o = (u8 *) h->to;
            n += h->size;
        }
    } while (i < n);
    idle();
    d = h->to;
    for (i = 0; i < h->size >> 2; i++) sum = (sum << 1 | sum >> 31) + d[i];
    if (sum != h->sum) fail();
#endif
    h->cycles = count() - t;
    h->bad = bad;
    h->reads = reads;
    decompress(h->to, h->unpack);
    osWritebackDCacheAll();
    osInvalICache((void *) 0x80000000, 0x4000);
    h->entry(h);
    fail();                                          /* it never comes back */
}
