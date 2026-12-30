#pragma once
#include "level.h"

#define FOV 62.0f /* degrees from top to bottom */

struct View {
    f32 x, y, z;    /* eye, map coordinates, z up */
    f32 fx, fy;     /* forward */
    s32 light;      /* added to every sector: muzzle flashes */
    s32 bright;     /* the player has a light */
    u32 time;       /* processor counts for finding what can be seen */
    s32 sky;        /* a piece of sky can be seen */
    u32 frame;
    s32 items, subs, vertices, commands; /* for the test tools */
};
extern struct View view;

struct Tile { u32 rom, end, offset; u8 w, h, alpha, pad; }; /* one entry per tile of tools/tiles.json, made by pack.py */

void tiles_load(const struct Tile *list, s32 count);
void draw_level(void);  /* everything that is ready for a new level */
void draw_world(void);  /* finds what can be seen from view and builds the display list */
Gfx *draw_map(s32 all); /* the lines seen so far, or all of them */
extern Gfx *worldList;
s32 seen(struct Sector *s);
s32 in_sight(f32 x, f32 y, f32 radius);
