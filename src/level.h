#pragma once
#include "game.h"

/* 2D map coordinates: x east, y north, in Mario units. The engine's z is -y. */
#define UNIT 3 /* Mario units per unit of the original maps */

struct Point { s16 x, y; };
struct Side { u16 sector; u8 top, mid, bottom, u, v, pad; };  /* materials, NONE: nothing */
struct Seg { u16 a, b, line; s16 offset; };                   /* bit 15 of line: back side */
struct Sub { u16 sector, seg; u8 segs, corners; u16 corner; };
struct Spawn { s16 x, y; u8 kind, angle, flags, done; };
struct Material { u8 tile, units, r, g, b, scroll, other, pad; }; /* units: how much of the map one repeat covers, in 8 map units; other: the material of the pressed switch, or itself */

#define NONE 0xFF
#define SKY 0xFE

struct Sector {
    f32 floor, ceil;
    u8 floorMat, ceilMat, light, special, tag;
    u8 lightNow, heard, dark; /* dark: the darkest neighbour */
    s16 lightTime;
    u32 seen;              /* frame in which it was drawn last */
    u16 line, lines;       /* its lines in level.sectorLines */
    s16 x, y;              /* middle, for sounds */
    struct Mover *mover;
};

enum { PIT_HOT = 20, PIT = 21 }; /* specials of sectors that are ours, set in tools/levels.py: pits without a way out, a jump goes higher there. The hot one hurts */
enum { L_BLOCK = 1, L_BLOCK_FOES = 2, L_TWO = 4, L_TOP_FREE = 8, L_BOTTOM_FREE = 16, L_SECRET = 32, L_QUIET = 64 /* stops sound */, L_HIDE = 128 /* not on the map */ };
struct Line {
    f32 x, y, dx, dy, length;
    u16 a, b, side[2], sector[2]; /* 0xFFFF: none */
    u8 flags, special, tag, pressed, extra, known; /* extra: height of the lowest texture under it, in 8 map units; known: the player has seen it */
    u32 mark;
};

struct Node { s16 x, y, dx, dy; u16 child[2]; s16 box[2][4]; }; /* bit 15 of child: sub. box: x0 y0 x1 y1 */

struct Level {
    struct Point *points; struct Side *sides; struct Seg *segs; struct Sub *subs; u16 *corners; struct Spawn *spawns; struct Material *mats;
    struct Sector *sectors; struct Line *lines; struct Node *nodes; u16 *sectorLines;
    s32 nPoints, nLines, nSides, nSectors, nSegs, nSubs, nCorners, nNodes, nSpawns, nMats;
};
extern struct Level level;

void *arena(u32 size);            /* memory until arena_reset */
extern u8 *arenaNext, *arenaBase;

void unpack(const u8 *in, u8 *out, u32 size);
void level_load(const u8 *packed, u32 size);
void lines_forget(void);           /* move.c: the lines of the level are new */
struct Sub *sub_at(f32 x, f32 y);
struct Sector *sector_at(f32 x, f32 y);
