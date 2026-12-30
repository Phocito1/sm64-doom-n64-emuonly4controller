/* Brings a packed level (tools/levels.py) into the form that the game works with. */
#include "level.h"

struct Level level;
u8 *arenaNext, *arenaBase;

void *arena(u32 size) {
    u8 *p = arenaNext;
    arenaNext += (size + 15) & ~15;
    if (arenaNext > (u8 *) 0x807C0000) {
        __builtin_trap(); /* the game's own crash screen */
    }
    return p;
}

struct PackedLine { u16 a, b, side[2]; u8 flags, special, tag, extra; };
struct PackedSector { s16 floor, ceil; u8 floorMat, ceilMat, light, special, tag, pad; };
struct PackedNode { s16 x, y, dx, dy; u16 child[2]; };

static void grow(s16 *box, const s16 *other) {
    if (other[0] < box[0]) box[0] = other[0];
    if (other[1] < box[1]) box[1] = other[1];
    if (other[2] > box[2]) box[2] = other[2];
    if (other[3] > box[3]) box[3] = other[3];
}

static void find_box(u32 child, s16 *box) {
    s32 i;
    box[0] = box[1] = 32767;
    box[2] = box[3] = -32768;
    if (child & 0x8000) {
        struct Sub *s = &level.subs[child & 0x7FFF];
        for (i = 0; i < s->corners; i++) {
            struct Point *p = &level.points[level.corners[s->corner + i]];
            s16 one[4] = { p->x, p->y, p->x, p->y };
            grow(box, one);
        }
        for (i = 0; i < s->segs; i++) { /* some have walls but no area */
            struct Point *a = &level.points[level.segs[s->seg + i].a], *b = &level.points[level.segs[s->seg + i].b];
            s16 one[4] = { min(a->x, b->x), min(a->y, b->y), max(a->x, b->x), max(a->y, b->y) };
            grow(box, one);
        }
    } else {
        struct Node *n = &level.nodes[child];
        for (i = 0; i < 2; i++) {
            find_box(n->child[i], n->box[i]);
            grow(box, n->box[i]);
        }
    }
}

void level_load(const u8 *packed, u32 size) {
    u32 *d = arena(size);
    s32 i, k, n;
    struct PackedLine *pl;
    struct PackedSector *ps;
    struct PackedNode *pn;
    s16 all[4];

    lines_forget();
    unpack(packed, (u8 *) d, size);
#define PART(k, count, at) (level.count = d[2 * (k)], (void *) ((u8 *) d + d[2 * (k) + 1])); (void) at
    level.points = PART(0, nPoints, 0);
    pl = PART(1, nLines, 0);
    level.sides = PART(2, nSides, 0);
    ps = PART(3, nSectors, 0);
    level.segs = PART(4, nSegs, 0);
    level.subs = PART(5, nSubs, 0);
    level.corners = PART(6, nCorners, 0);
    pn = PART(7, nNodes, 0);
    level.spawns = PART(8, nSpawns, 0);
    level.mats = PART(9, nMats, 0);

    level.sectors = arena(level.nSectors * sizeof(struct Sector));
    bzero(level.sectors, level.nSectors * sizeof(struct Sector));
    for (i = 0; i < level.nSectors; i++) {
        struct Sector *s = &level.sectors[i];
        s->floor = ps[i].floor;
        s->ceil = ps[i].ceil;
        s->floorMat = ps[i].floorMat;
        s->ceilMat = ps[i].ceilMat;
        s->light = s->lightNow = ps[i].light;
        s->special = ps[i].special;
        s->tag = ps[i].tag;
    }
    level.lines = arena(level.nLines * sizeof(struct Line));
    bzero(level.lines, level.nLines * sizeof(struct Line));
    for (i = n = 0; i < level.nLines; i++) {
        struct Line *l = &level.lines[i];
        struct Point *a = &level.points[pl[i].a], *b = &level.points[pl[i].b];
        l->x = a->x;
        l->y = a->y;
        l->dx = b->x - a->x;
        l->dy = b->y - a->y;
        l->length = sqrtf(l->dx * l->dx + l->dy * l->dy);
        l->a = pl[i].a;
        l->b = pl[i].b;
        l->flags = pl[i].flags;
        l->special = pl[i].special;
        l->tag = pl[i].tag;
        l->extra = pl[i].extra;
        for (k = 0; k < 2; k++) {
            l->side[k] = pl[i].side[k];
            l->sector[k] = 0xFFFF;
            if (l->side[k] != 0xFFFF) l->sector[k] = level.sides[l->side[k]].sector;
        }
        if (l->sector[1] == 0xFFFF) l->flags &= ~L_TWO, l->flags |= L_BLOCK;
        if (l->sector[0] != 0xFFFF) level.sectors[l->sector[0]].lines++, n++;
        if (l->sector[1] != 0xFFFF && l->sector[1] != l->sector[0]) level.sectors[l->sector[1]].lines++, n++;
    }
    level.sectorLines = arena(n * 2);
    for (i = n = 0; i < level.nSectors; i++) {
        level.sectors[i].line = n;
        n += level.sectors[i].lines;
        level.sectors[i].lines = 0;
    }
    for (i = 0; i < level.nLines; i++) {
        struct Line *l = &level.lines[i];
        for (k = 0; k < 2; k++) {
            if (l->sector[k] != 0xFFFF && (k == 0 || l->sector[1] != l->sector[0])) {
                struct Sector *s = &level.sectors[l->sector[k]];
                level.sectorLines[s->line + s->lines++] = i;
            }
        }
    }
    for (i = 0; i < level.nSectors; i++) {
        struct Sector *s = &level.sectors[i];
        f32 x0 = 32767, y0 = 32767, x1 = -32768, y1 = -32768;
        for (k = 0; k < s->lines; k++) {
            struct Line *l = &level.lines[level.sectorLines[s->line + k]];
            x0 = min(x0, min(l->x, l->x + l->dx));
            y0 = min(y0, min(l->y, l->y + l->dy));
            x1 = max(x1, max(l->x, l->x + l->dx));
            y1 = max(y1, max(l->y, l->y + l->dy));
        }
        s->x = (x0 + x1) / 2;
        s->y = (y0 + y1) / 2;
    }
    level.nodes = arena(level.nNodes * sizeof(struct Node));
    for (i = 0; i < level.nNodes; i++) bcopy(&pn[i], &level.nodes[i], sizeof(struct PackedNode));
    find_box(level.nNodes ? level.nNodes - 1 : 0x8000, all);
}

struct Sub *sub_at(f32 x, f32 y) {
    u32 n = level.nNodes ? level.nNodes - 1 : 0x8000;
    while (!(n & 0x8000)) {
        struct Node *p = &level.nodes[n];
        n = p->child[(x - p->x) * p->dy - (y - p->y) * p->dx <= 0];
    }
    return &level.subs[n & 0x7FFF];
}

struct Sector *sector_at(f32 x, f32 y) {
    return &level.sectors[sub_at(x, y)->sector];
}
