/* What travels through the controller ports. Used by the loader and by src/stream.c. docs/DEVICE.md has the same in words. */
struct Header {                 /* the first 48 bytes that come in, then words of the loader's own */
    u32 magic, size;            /* 'COIN'; bytes of the first part */
    u32 *to;                    /* where it is loaded to */
    void *unpack;               /* and where to it is unpacked (MIO0) */
    void (*entry)(struct Header *h);
    u32 sum;                    /* of the first part, four controllers only */
    u32 mode;                   /* 0: the data device in port 2, 1: controllers 2 to 4 */
    u8 *streamTo;               /* the second part comes while the game runs */
    u32 streamSize, streamSum, streamBlock; /* streamBlock: its first block, device only */
    u32 none;
    u32 cycles, bad, headSum, reads;
};
#define MAGIC 0x434F494E

#define SI ((volatile u32 *) 0xA4800000)
#define SI_READ 1
#define SI_WRITE 4
#define PIF_RAM 0x1FC007C0

/* One read of the device: FF 01 04 01, the player's controller (4 bytes), FF 01 33 26, 48 bytes of the block, checksum (3 bytes), control byte.
   So the player's buttons come with every block. */
#define BLOCK 48
#define ASK_PLAYER 0xFF010401
#define ASK_BLOCK 0xFF013326
#define SEEK 0x00030127         /* nothing for port 1; port 2: 27 high low, one byte comes back */

/* CRC-24 (864CFB) of the 48 bytes. Its start value holds the number of the block, so a block from another place is noticed too */
static inline s32 block_good(volatile u32 *p, u32 number) {
    u32 c = 0xB704CE ^ number, i, w, bits;
    if (p[2] != ASK_BLOCK) return 0; /* no answer: the length has an error bit */
    for (i = 3; i < 15; i++) {
        w = p[i];
        for (bits = 0; bits < 32; bits++) {
            c = c << 1 ^ (((c >> 23) ^ (w >> 31)) & 1 ? 0x864CFB : 0);
            w <<= 1;
        }
    }
    return c << 8 == (p[15] & 0xFFFFFF00);
}

/* Four controllers: 3 bytes and 6 bits from each, the buttons that do not exist (bits 22 and 23) stay 0 */
#define PAD_ANSWER 0xFF010401
