/* The worlds come in while the game runs: through port 2 from the data device, or through ports 2 to 4 from replay devices. Port 1 belongs to the player and is read with every piece.
   As long as data comes this thread owns the controller ports. Then the game reads its controllers itself again. */
#include "game.h"
#include "../start/transfer.h"
#include "stream.h"

#define STACK 0x1000
#define PRIORITY 30 /* above the sound (20) and the game (10): it only has a few microseconds of work each time */
#define SYNC2 0x430F494E /* controllers 2 to 4 say this once, the data begins with the next read */
#define SYNC3 0x530F5452
#define SYNC4 0x450F414D

static struct Header info;
static OSThread thread;
static u8 stack[STACK] __attribute__((aligned(16)));
static OSMesgQueue queue;
static OSMesg letters[4];
static u32 raw[16] __attribute__((aligned(64)));
#define buffer ((volatile u32 *) ((u32) raw | 0x20000000))
static volatile u32 have, state, bad, playerNow; /* have: bytes that are there; state: STREAM_... */

u32 stream_bad(void) { return info.bad + bad; }
u32 stream_state(void) { return state; }
u32 stream_have(void) { return have; }
s32 stream_ready(u32 end) { return state == STREAM_DONE || (u32) (info.streamTo - packed) + have >= end; }
u32 stream_percent(u32 end) {
    u32 first = info.streamTo - packed;
    return end <= first ? 100 : have * 100 / (end - first);
}
u8 *stream_end(void) { return info.streamTo + info.streamSize + BLOCK; } /* the last block may be longer than what is left */

static void transfer(s32 way) { /* 64 bytes to or from the controller chip */
    OSMesg m;
    while (SI[6] & 3) {}
    SI[0] = (u32) raw & 0x1FFFFFFF;
    SI[way] = PIF_RAM;
    osRecvMesg(&queue, &m, OS_MESG_BLOCK);
}

static void command(u32 a, u32 b, u32 c) {
    s32 i;
    buffer[0] = a;
    buffer[1] = b;
    buffer[2] = c;
    for (i = 3; i < 15; i++) buffer[i] = -1;
    buffer[15] = 0xFFFFFF01;
    transfer(SI_WRITE);
}

static s32 from_device(void) {
    u32 number = info.streamBlock, row = 0, i;
    s32 seek = TRUE;
    while (have < info.streamSize) {
        if (seek) {
            command(SEEK, number << 16 | 0xFFFE, -1);
            transfer(SI_READ);
            command(ASK_PLAYER, -1, ASK_BLOCK);
            seek = FALSE;
        }
        transfer(SI_READ);
        if (buffer[0] == ASK_PLAYER) playerNow = buffer[1];
        if (block_good(buffer, number)) {
            u32 *d = (u32 *) (info.streamTo + have);
            for (i = 3; i < 15; i++) *d++ = buffer[i];
            have += BLOCK;
            number++;
            row = 0;
        } else {
            bad++;
            seek = TRUE;
            if (++row == 2000) return FALSE;
        }
    }
    return TRUE;
}

static s32 from_controllers(void) {
    u8 *d = info.streamTo, *end = d + info.streamSize;
    u32 sum = 0, wait = 0, started = FALSE, k, n;
    while (d < end) {
        u8 b[12];
        u32 bits = 0;
        transfer(SI_READ);
        if (buffer[0] == PAD_ANSWER) playerNow = buffer[1];
        if (buffer[2] != PAD_ANSWER || buffer[4] != PAD_ANSWER || buffer[6] != PAD_ANSWER) return FALSE; /* nobody can say it again */
        if (!started) {
            started = buffer[3] == SYNC2 && buffer[5] == SYNC3 && buffer[7] == SYNC4;
            if (++wait == 5000) return FALSE;
            continue;
        }
        for (k = n = 0; k < 3; k++) {
            u32 w = buffer[3 + 2 * k];
            b[n++] = w >> 8;
            b[n++] = w;
            b[n++] = w >> 24;
            bits = bits << 6 | (w >> 16 & 63);
        }
        b[9] = bits >> 10;
        b[10] = bits >> 2;
        for (k = 0; k < 11 && d < end; k++) {
            sum = (sum << 1 | sum >> 31) + b[k];
            *d++ = b[k];
        }
        have = d - info.streamTo;
    }
    return sum == info.streamSum;
}

static void work(void *arg) {
    OSMesg m;
    s32 good = info.mode ? from_controllers() : from_device();
    osSetEventMesg(OS_EVENT_SI, &gSIEventMesgQueue, NULL); /* back to the game, nothing travels now */
    __osContLastCmd = 0xFE;                                /* so that it sends its own command again */
    state = good ? STREAM_DONE : STREAM_BROKEN;
    for (;;) osRecvMesg(&queue, &m, OS_MESG_BLOCK);
}

/* h: what the loader has read, in memory that the game is about to use */
void stream_keep(struct Header *h) { info = *h; }

void stream_start(void) {
    OSMesg m;
    while (osRecvMesg(&gSIEventMesgQueue, &m, OS_MESG_NOBLOCK) == 0) {} /* from the loader's transfers */
    osWritebackDCache(raw, sizeof(raw)); /* the zeros of the start must not come later than the data */
    osInvalDCache(raw, sizeof(raw));
    if (!info.streamSize) {
        state = STREAM_DONE;
        __osContLastCmd = 0xFE;
        return;
    }
    osCreateMesgQueue(&queue, letters, 4);
    osSetEventMesg(OS_EVENT_SI, &queue, NULL);
    thread.next = NULL;
    thread.queue = NULL;
    osCreateThread(&thread, 21, work, NULL, stack + STACK, PRIORITY);
    osStartThread(&thread);
}

/* in the place of osContStartReadData, once per picture */
void stream_controllers(void) {
    static s32 mine = TRUE;
    static u8 ports;
    if (mine) {
        ports = gControllerBits;
        mine = FALSE;
    }
    if (state == STREAM_RUNS) {
        gControllerBits = 0; /* so read_controller_inputs takes what is in gControllerPads */
        gControllerPads[0].button = playerNow >> 16;
        gControllerPads[0].stick_x = playerNow >> 8;
        gControllerPads[0].stick_y = playerNow;
        gControllerPads[0].errnum = 0;
    } else {
        gControllerBits = ports;
        osContStartReadData(&gSIEventMesgQueue);
    }
}
