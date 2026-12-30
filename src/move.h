#pragma once
#include "level.h"

/* A body is an upright cylinder in map coordinates, z is its lowest point. */
struct Body {
    f32 x, y, z, vx, vy, vz;
    f32 radius, height, step;  /* step: the highest edge that it walks up */
    f32 floor, ceil;           /* of the opening that it is in */
    struct Sector *sector;     /* under its middle */
    struct Line *wall;         /* last line that stopped it, or NULL */
    f32 wallX, wallY;          /* direction away from that line */
    u8 player, fly, ground, noDrop; /* noDrop: does not walk over edges higher than step */
};

struct Hit { f32 t, x, y, z; struct Line *line; struct Sector *sector; s32 kind; }; /* kind 0 nothing, 1 wall, 2 floor, 3 ceiling, 4 sky */

s32 lines_near(f32 x, f32 y, f32 radius, struct Line **out, s32 most);
s32 body_blocked(struct Body *b, struct Line *l);
void body_move(struct Body *b, f32 dx, f32 dy);
void body_place(struct Body *b);
s32 ray(f32 x0, f32 y0, f32 z0, f32 x1, f32 y1, f32 z1, struct Hit *hit);
f32 line_side(struct Line *l, f32 x, f32 y); /* > 0: in front */
void patch_engine(void);
