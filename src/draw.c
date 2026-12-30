/* Draws the level with the game's graphics microcode. The BSP tree is walked front to back; a bit per screen column says where a solid wall has been seen,
   so only what is really visible reaches the graphics chip. Vertices are made anew every frame, so moving floors and doors need nothing special. */
#include "draw.h"

#define NEAR 12.0f
#define ITEMS 3000
#define VERTICES 9000
#define COMMANDS 9000

enum { WALL_TOP, WALL_MID, WALL_BOTTOM, WALL_GRATE, FLOOR, CEILING };

struct View view;
Gfx *worldList;

static struct { u32 rom, w, h, alpha; u16 *image; } tiles[256];
static struct Eye { f32 d, l; s16 x, y; u16 frame, fade; } *eye; /* points as seen from the eye: depth, distance to the right, place, darkness; one line of the cache */
static s16 *segLength;
static struct Item { u16 next, index; u8 part; } items[ITEMS];
static u16 first[256];
static s32 nItems;
static u32 covered[10];
/* What can still be seen, for every four columns: distance of the solid wall behind which there is nothing, and the limits between ceilings and floors nearer by, in 1/1024 of a pixel from the middle, down is more */
static struct Open { f32 wall; s32 top, bottom; } open[80];
static f32 scaleX;
static Vtx *vertexPool[2], *vtx;
static Gfx *gfxPool[2];

static s32 column(f32 v) {
    return v <= 0 ? 0 : v >= 320 ? 320 : (s32) v;
}

s32 seen(struct Sector *s) { return s->seen == view.frame; }

/* can something round be seen at this place, or is it out of the picture or behind walls? */
s32 in_sight(f32 x, f32 y, f32 radius) {
    f32 dx = x - view.x, dy = y - view.y, d = dx * view.fx + dy * view.fy, l = dx * view.fy - dy * view.fx, near = d - radius;
    s32 from, to;
    if (d < -radius) return FALSE;
    if (near < 80) return TRUE;
    from = column(158 + (l - radius) / (l < radius ? near : d) * scaleX);
    to = column(162 + (l + radius) / (l > -radius ? near : d) * scaleX);
    if (from >= to) return FALSE;
    for (from >>= 2; from < (to + 3) >> 2; from++) if (open[from].wall > near) return TRUE;
    return FALSE;
}

/* The tiles come from the cartridge once. A block that holds some is unpacked into free memory and only the tiles are kept. */
void tiles_load(const struct Tile *list, s32 count) {
    u8 *data = arenaNext + 0x80000, *in = data + 0x60000;
    s32 i, k;
    for (i = 0; i < count; i++) {
        if (tiles[i].image) continue;
        rom_read(in, list[i].rom, (list[i].end - list[i].rom + 15) & ~15);
        decompress(in, data);
        for (k = i; k < count; k++) {
            if (list[k].rom != list[i].rom) continue;
            tiles[k].w = list[k].w;
            tiles[k].h = list[k].h;
            tiles[k].alpha = list[k].alpha;
            tiles[k].image = arena(list[k].w * list[k].h * 2);
            bcopy(data + list[k].offset, tiles[k].image, list[k].w * list[k].h * 2);
        }
    }
    for (i = 0; i < 2; i++) {
        vertexPool[i] = arena(VERTICES * sizeof(Vtx));
        gfxPool[i] = arena(COMMANDS * sizeof(Gfx));
    }
}

static void prepare_materials(void);

void draw_level(void) {
    s32 i;
    eye = arena(level.nPoints * sizeof(*eye));
    bzero(eye, level.nPoints * sizeof(*eye));
    for (i = 0; i < level.nPoints; i++) eye[i].x = level.points[i].x, eye[i].y = level.points[i].y;
    segLength = arena(level.nSegs * 2);
    for (i = 0; i < level.nSegs; i++) {
        struct Point *a = &level.points[level.segs[i].a], *b = &level.points[level.segs[i].b];
        f32 x = b->x - a->x, y = b->y - a->y;
        segLength[i] = sqrtf(x * x + y * y) + 0.5f;
    }
    prepare_materials();
    view.frame = 1;
}

static __attribute__((noinline)) void turn(struct Eye *p, u32 frame) {
    f32 x = p->x - view.x, y = p->y - view.y, d = x * view.fx + y * view.fy;
    s32 fade = 256 - (s32) (d * (256 / 8000.0f));
    p->d = d;
    p->l = x * view.fy - y * view.fx;
    p->frame = frame;
    p->fade = fade < 31 ? 31 : fade > 270 ? 270 : fade;
}

static inline void look(struct Eye *p, u32 frame) {
    if (p->frame != frame) turn(p, frame);
}
/* is any of the columns from..to-1 still open? */
static s32 is_open(s32 from, s32 to) {
    while (from < to) {
        u32 mask = 0xFFFFFFFF << (from & 31);
        s32 next = (from & ~31) + 32;
        if (next > to) mask &= 0xFFFFFFFF >> (next - to);
        if (~covered[from >> 5] & mask) return TRUE;
        from = next;
    }
    return FALSE;
}

static void cover(s32 from, s32 to) {
    while (from < to) {
        u32 mask = 0xFFFFFFFF << (from & 31);
        s32 next = (from & ~31) + 32;
        if (next > to) mask &= 0xFFFFFFFF >> (next - to);
        covered[from >> 5] |= mask;
        from = next;
    }
}

/* A passage from one height to another hides what is behind its step and its lintel. From column from to column to, a straight line from ya at la to yb at lb; far: its greatest distance. */
static void narrow(s32 from, s32 to, f32 la, f32 lb, f32 ya, f32 yb, f32 far, s32 floor) {
    s32 y, dy = 0, more, i;
    from = (from + 1) >> 2;
    to = (to + 1) >> 2;
    if (from >= to) return;
    if (lb - la < 4) {
        y = (floor ? max(ya, yb) : min(ya, yb)) * 1024;
    } else {
        f32 slope = (yb - ya) / (lb - la);
        dy = slope * 4096;
        y = (ya + (from * 4 + 2 - la) * slope) * 1024;
    }
    more = ((dy < 0 ? -dy : dy) >> 1) + 1024;
    y += floor ? more : -more;
    for (i = from; i < to; i++, y += dy) {
        struct Open *o = &open[i];
        if (floor) {
            if (y >= o->bottom) continue;
            o->bottom = y;
        } else {
            if (y <= o->top) continue;
            o->top = y;
        }
        if (o->top >= o->bottom) {
            covered[i >> 3] |= 15u << (i & 7) * 4;
            if (o->wall > far) o->wall = far;
        }
    }
}

/* the highest and the lowest place that is still open in these columns, in pixels from the middle */
static void limits(s32 from, s32 to, f32 *top, f32 *bottom) {
    s32 a = 0x7FFFFFFF, b = -0x7FFFFFFF, i;
    for (i = from >> 2; i < (to + 3) >> 2; i++) {
        s32 t = open[i].top, u = open[i].bottom;
        if (t >= u) continue;
        if (t < a) a = t;
        if (u > b) b = u;
    }
    *top = a * (1 / 1024.0f) - 1;
    *bottom = b * (1 / 1024.0f) + 1;
}

static s32 all_covered(void) {
    s32 i;
    for (i = 0; i < 10; i++) if (covered[i] != 0xFFFFFFFF) return FALSE;
    return TRUE;
}

/* the two corners of a box that are its left and its right edge, seen from one of the eight sides: x and y of the left, x and y of the right one */
static s32 box_visible(const s16 *box) {
    static const u8 corners[9][4] = { { 2, 3, 0, 1 }, { 2, 3, 0, 3 }, { 2, 1, 0, 3 }, { 0, 3, 0, 1 }, { 0 }, { 2, 1, 2, 3 }, { 0, 3, 2, 1 }, { 0, 1, 2, 1 }, { 0, 1, 2, 3 } };
    const f32 vx = view.x, vy = view.y, fx = view.fx, fy = view.fy;
    s32 side = (vx <= box[0] ? 0 : vx < box[2] ? 1 : 2) + (vy >= box[3] ? 0 : vy > box[1] ? 3 : 6), from = 0, to = 320;
    const u8 *c = corners[side];
    f32 xa, ya, xb, yb, da, db;
    if (side == 4) return TRUE;
    xa = box[c[0]] - vx, ya = box[c[1]] - vy;
    xb = box[c[2]] - vx, yb = box[c[3]] - vy;
    da = xa * fx + ya * fy;
    db = xb * fx + yb * fy;
    if (da <= 0 && db <= 0) return FALSE;
    if (da > NEAR) from = column(159 + (xa * fy - ya * fx) / da * scaleX);
    if (db > NEAR) to = column(162 + (xb * fy - yb * fx) / db * scaleX);
    return from < to && is_open(from, to);
}
static void add(u32 material, u32 index, u32 part) {
    if (part < FLOOR && material < SKY && level.lines[level.segs[index].line & 0x7FFF].pressed) material = level.mats[material].other;
    if (nItems < ITEMS && material < SKY) {
        struct Item *it = &items[++nItems - 1];
        it->index = index;
        it->part = part;
        it->next = first[material];
        first[material] = nItems;
    }
}

static inline f32 Y(f32 z, f32 size) { return (view.z - z) * size; } /* line of the picture, from the middle, down is more */

static inline void visit_seg(u32 n, struct Eye *eyes, u32 frame) {
    struct Seg *g = &level.segs[n];
    struct Line *line = &level.lines[g->line & 0x7FFF];
    u32 back = g->line >> 15;
    struct Eye *a = &eyes[g->a], *b = &eyes[g->b];
    struct Sector *s, *o;
    struct Side *side;
    f32 da, la, db, lb, sa, sb, top, bottom;
    s32 from, to;

    if ((view.x - a->x) * (b->y - a->y) - (view.y - a->y) * (b->x - a->x) <= 0) return;
    look(a, frame);
    look(b, frame);
    da = a->d, la = a->l;
    db = b->d, lb = b->l;
    if (da < NEAR && db < NEAR) return;
    if (da < NEAR) la += (lb - la) * (NEAR - da) / (db - da), da = NEAR;
    else if (db < NEAR) lb += (la - lb) * (NEAR - db) / (da - db), db = NEAR;
    sa = scaleX / da;
    sb = scaleX / db;
    la = 160 + la * sa;
    lb = 160 + lb * sb;
    from = column(la);
    to = column(lb + 1);
    if (!is_open(from, to)) return;
    line->known = TRUE;

    side = &level.sides[line->side[back]];
    s = &level.sectors[side->sector];
    if (line->sector[!back] == 0xFFFF) {
        add(side->mid, n, WALL_MID);
    } else {
        o = &level.sectors[line->sector[!back]];
        s32 step = o->floor > s->floor, lintel = o->ceil < s->ceil && !(o->ceilMat == SKY && s->ceilMat == SKY);
        if (step || lintel || side->mid != NONE) limits(from, to, &top, &bottom);
        if (step && max(Y(s->floor, sa), Y(s->floor, sb)) > top && min(Y(o->floor, sa), Y(o->floor, sb)) < bottom) add(side->bottom, n, WALL_BOTTOM);
        if (lintel && max(Y(o->ceil, sa), Y(o->ceil, sb)) > top && min(Y(s->ceil, sa), Y(s->ceil, sb)) < bottom) add(side->top, n, WALL_TOP);
        if (side->mid != NONE && max(Y(s->floor, sa), Y(s->floor, sb)) > top && min(Y(s->ceil, sa), Y(s->ceil, sb)) < bottom) add(side->mid, n, WALL_GRATE);
        if (o->ceil > s->floor && o->floor < s->ceil && o->ceil > o->floor) {
            from = column(la + 0.5f), to = column(lb + 0.5f);
            if (o->floor != s->floor && s->floorMat != SKY) {
                f32 z = step && side->bottom < SKY ? o->floor : s->floor;
                narrow(from, to, la, lb, Y(z, sa), Y(z, sb), max(da, db), TRUE);
            }
            if (o->ceil != s->ceil && (lintel ? side->top < SKY : s->ceilMat != SKY)) {
                f32 z = lintel ? o->ceil : s->ceil;
                narrow(from, to, la, lb, Y(z, sa), Y(z, sb), max(da, db), FALSE);
            }
            return;
        }    }
    cover(column(la + 0.5f), column(lb + 0.5f));
    da = max(da, db);
    for (from = (from + 3) >> 2; from < to >> 2; from++) if (open[from].wall > da) open[from].wall = da;
}

static void visit_sub(u32 n) {
    struct Sub *sub = &level.subs[n];
    struct Sector *s = &level.sectors[sub->sector];
    struct Eye *eyes = eye;
    u32 frame = (u16) view.frame;
    s32 i;
    s->seen = view.frame;
    view.subs++;
    if (sub->corners > 2) {
        const u16 *corner = &level.corners[sub->corner];
        f32 left = 1e6f, right = -1e6f, far = 0, near = 1e6f, top = -1e6f, bottom = 1e6f;
        for (i = sub->corners; i > 0; i--) {
            struct Eye *p = &eyes[*corner++];
            f32 x, d;
            look(p, frame);
            d = p->d;
            if (d < near) near = d;
            if (near < NEAR) continue; /* all of them have to be looked at */
            x = p->l / d;
            if (x < left) left = x;
            if (x > right) right = x;
            if (d > far) far = d;
        }
        if (near >= NEAR) {
            s32 from = column(160 + left * scaleX), to = column(161 + right * scaleX);
            top = 1e6f, bottom = -1e6f;
            if (from < to && is_open(from, to)) limits(from, to, &top, &bottom);
            far = scaleX / far;
        } else {
            far = 0;
        }
        if (view.z > s->floor && Y(s->floor, far) < bottom) add(s->floorMat, n, FLOOR);
        if (view.z < s->ceil && Y(s->ceil, far) > top) add(s->ceilMat, n, CEILING);
        if (s->ceilMat == SKY) view.sky = TRUE;
    }
    for (i = 0; i < sub->segs; i++) visit_seg(sub->seg + i, eyes, frame);
}

static void find_visible(void) {
    u32 stack[128], n;
    s32 top = 0;
    stack[top++] = level.nNodes ? level.nNodes - 1 : 0x8000;
    while (top) {
        n = stack[--top];
        if (n & 0x10000) { /* a far side: worth a look only now */
            struct Node *p = &level.nodes[(n & 0xFFFF) >> 1];
            if (all_covered()) return;
            if (!box_visible(p->box[n & 1])) continue;
            n = p->child[n & 1];
        }
        while (!(n & 0x8000)) {
            struct Node *p = &level.nodes[n];
            u32 side = (view.x - p->x) * p->dy - (view.y - p->y) * p->dx <= 0;
            stack[top++] = 0x10000 | n << 1 | !side;
            n = p->child[side];
        }
        visit_sub(n & 0x7FFF);
    }
}

/* ---- making vertices and commands ---- */

static Gfx *gfx, *slot;    /* slot: the place for the command that loads the vertices of this batch */
static Vtx *batch;
static u32 batched;

static void flush(void) {
    if (batched) {
        Gfx *g = slot;
        gSPVertex(g, VIRTUAL_TO_PHYSICAL(batch), batched, 0);
    } else if (slot) {
        gfx = slot;
    }
    slot = NULL;
    batched = 0;
}

static u32 room(u32 n) { /* -> number of the first of n new vertices */
    u32 k;
    if (batched + n > 16) flush();
    if (!slot) {
        slot = gfx++;
        batch = vtx;
    }
    k = batched;
    batched += n;
    return k;
}

/* Everything below counts in whole numbers: conversions from float are slow on this processor. */
static struct { s32 texels, u, v, span; } mats[256]; /* texture steps per unit * 1024; masks for one repeat; size of a repeat in units for floors */

static void prepare_materials(void) {
    s32 i;
    for (i = 0; i < level.nMats; i++) {
        struct Material *m = &level.mats[i];
        mats[i].texels = tiles[m->tile].w * 32 * 1024 / (m->units * 8 * UNIT);
        mats[i].u = tiles[m->tile].w * 32 - 1;
        mats[i].v = tiles[m->tile].h * 32 - 1;
        mats[i].span = m->units * 8 * UNIT * (tiles[m->tile].h > 32 ? 2 : 1);
    }
}

static inline u32 *corner(u32 *w, struct Eye *p, s32 z, s32 u, s32 v, s32 light) {
    s32 c = light >> 8;
    __asm__ volatile("cache 0xD, 0(%0)" : : "r"(w)); /* a vertex is one line of the cache, and all of it will be written: no need to fetch it */
    if (c > 255) c = 255;
    w[0] = p->x << 16 | (z & 0xFFFF);
    w[1] = -p->y << 16;
    w[2] = u << 16 | (v & 0xFFFF);
    w[3] = c * 0x01010100 | 255;
    return w + 4;
}

/* n - 2 triangles round the vertex number k: G_TRI1 with the numbers times 10 */
static inline void fan(u32 k, s32 n) {
    u32 *w = (u32 *) gfx, order = k * 0x0A0A0A + 0x0A14;
    for (n -= 2; n > 0; n--, order += 0x0A0A) {
        *w++ = (u32) G_TRI1 << 24;
        *w++ = order;
    }
    gfx = (Gfx *) w;
}

static s32 light_of(struct Sector *s, s32 more) {
    s32 c = 64 + ((s->lightNow + view.light) * 209 >> 8) + more;
    return view.bright && c < 200 ? 200 : c < 0 ? 0 : c;
}

static void wall(s32 mat, u32 n, u32 part) {
    struct Seg *g = &level.segs[n];
    struct Line *line = &level.lines[g->line & 0x7FFF];
    u32 back = g->line >> 15, k;
    struct Side *side = &level.sides[line->side[back]];
    struct Sector *s = &level.sectors[side->sector], *o = line->sector[!back] == 0xFFFF ? s : &level.sectors[line->sector[!back]];
    struct Eye *a = &eye[g->a], *b = &eye[g->b];
    s32 top = s->ceil, bottom = s->floor, zero = top, texels = mats[mat].texels, u, v, w, len, light;

    if (part == WALL_TOP) {
        bottom = max((s32) o->ceil, bottom);
        zero = line->flags & L_TOP_FREE ? top : (s32) o->ceil;
    } else if (part == WALL_BOTTOM) {
        if (!(line->flags & L_BOTTOM_FREE)) zero = o->floor;
        top = min((s32) o->floor, top);
    } else if (part == WALL_GRATE) {
        s32 tall = (mats[mat].v + 1) * 1024 / texels;
        top = min(top, (s32) o->ceil);
        bottom = max(bottom, (s32) o->floor);
        zero = line->flags & L_BOTTOM_FREE ? bottom : top;
        if (top - bottom > tall && !(line->flags & L_BLOCK)) top = bottom + tall;
    } else if (line->flags & L_BOTTOM_FREE) {
        zero = bottom;
    }
    if (top <= bottom) return;
    len = segLength[n] * texels >> 10;
    if (len > 30000) len = 30000;
    u = ((g->offset + side->u * UNIT) * texels >> 10) & mats[mat].u;
    if (line->special == 48 && !back) u = (u + (gGlobalTimer * 3 * texels >> 10)) & mats[mat].u; /* a wall that runs to the side */
    v = ((zero + side->v * UNIT - top) * texels >> 10) & mats[mat].v;
    w = v + ((top - bottom) * texels >> 10);
    light = light_of(s, a->x == b->x ? 14 : a->y == b->y ? -14 : 0);
    k = room(4);
    {
        s32 la = light * a->fade, lb = light * b->fade;
        u32 *to = (u32 *) vtx;
        to = corner(to, a, top, u, v, la);
        to = corner(to, b, top, u + len, v, lb);
        to = corner(to, b, bottom, u + len, w, lb);
        vtx = (Vtx *) corner(to, a, bottom, u, w, la);
    }
    fan(k, 4);
}

static void plane(s32 mat, u32 n, u32 part) {
    struct Sub *sub = &level.subs[n];
    struct Sector *s = &level.sectors[sub->sector];
    u16 *c = &level.corners[sub->corner];
    struct Eye *eyes = eye;
    u32 *to;
    s32 texels = mats[mat].texels, span = mats[mat].span, z = part == FLOOR ? s->floor : s->ceil, u, v, shift = 0, light = light_of(s, 0), i;
    u32 k;

    {   /* counted from the middle, so that the texture of large floors stays inside s10.5 */
        s32 x0 = 32767, y0 = 32767, x1 = -32768, y1 = -32768;
        for (i = 0; i < sub->corners; i++) {
            struct Eye *p = &eyes[c[i]];
            x0 = min(x0, p->x), x1 = max(x1, p->x), y0 = min(y0, p->y), y1 = max(y1, p->y);
        }
        u = (x0 + x1) / 2 / span * span;
        v = (y0 + y1) / 2 / span * span;
    }
    if (level.mats[mat].scroll) shift = (gGlobalTimer * level.mats[mat].scroll & 1023) * 2;
    k = room(sub->corners);
    to = (u32 *) vtx;
    for (i = sub->corners; i > 0; i--) {
        struct Eye *p = &eyes[*c++];
        to = corner(to, p, z, ((p->x - u) * texels >> 10) + shift, ((v - p->y) * texels >> 10) + shift, light * p->fade);
    }
    vtx = (Vtx *) to;
    fan(k, sub->corners);
}
void draw_world(void) {
    s32 i, n, m, alpha = FALSE;
    Vtx *vEnd;
    Gfx *gEnd;

    if (!(++view.frame & 0xFFFF)) view.frame++; /* 0 means: never looked at */
    view.sky = view.subs = 0;
    scaleX = 160 * 0.75f / (sins((s32) (FOV * 91.0222f)) / coss((s32) (FOV * 91.0222f)));
    bzero(covered, sizeof(covered));
    for (i = 0; i < 80; i++) open[i].wall = 1e6f, open[i].top = -120 * 1024, open[i].bottom = 120 * 1024;
    bzero(first, sizeof(first));
    nItems = 0;
    n = osGetCount();
    find_visible();
    view.time = osGetCount() - n;

    vtx = vertexPool[gGlobalTimer & 1];
    vEnd = vtx + VERTICES - 16;
    worldList = gfx = gfxPool[gGlobalTimer & 1];
    gEnd = gfx + COMMANDS - 64 - 8 * level.nMats;
    gDPPipeSync(gfx++);
    gSPClearGeometryMode(gfx++, G_LIGHTING | G_CULL_BOTH);
    gDPSetCombineMode(gfx++, G_CC_MODULATERGBA, G_CC_MODULATERGBA);
    gSPTexture(gfx++, 0xFFFF, 0xFFFF, 0, G_TX_RENDERTILE, G_ON);
    gSPClipRatio(gfx++, FRUSTRATIO_6); /* what sticks out of the picture is left to the pixel stage: cutting is slow */
    for (alpha = 0; alpha < 2; alpha++) {
        if (alpha) gDPPipeSync(gfx++);
        if (alpha) gDPSetRenderMode(gfx++, G_RM_AA_ZB_TEX_EDGE, G_RM_AA_ZB_TEX_EDGE2);
        for (m = 0; m < level.nMats; m++) {
            struct Material *mat = &level.mats[m];
            u32 w = tiles[mat->tile].w, h = tiles[mat->tile].h;
            if (!first[m] || tiles[mat->tile].alpha != (u32) alpha) continue;
            gDPLoadTextureBlock(gfx++, VIRTUAL_TO_PHYSICAL(tiles[mat->tile].image), G_IM_FMT_RGBA, G_IM_SIZ_16b, w, h, 0, G_TX_WRAP, G_TX_WRAP, w == 64 ? 6 : w == 32 ? 5 : 4,
                                h == 64 ? 6 : h == 32 ? 5 : 4, G_TX_NOLOD, G_TX_NOLOD);
            for (n = first[m]; n && vtx < vEnd && gfx < gEnd; n = items[n - 1].next) {
                struct Item *it = &items[n - 1];
                if (it->part < FLOOR) wall(m, it->index, it->part);
                else plane(m, it->index, it->part);
            }
            flush();
        }
    }
    gDPPipeSync(gfx++);
    if (alpha) gDPSetRenderMode(gfx++, G_RM_AA_ZB_OPA_SURF, G_RM_AA_ZB_OPA_SURF2);
    gSPTexture(gfx++, 0xFFFF, 0xFFFF, 0, G_TX_RENDERTILE, G_OFF);
    gDPSetCombineMode(gfx++, G_CC_SHADE, G_CC_SHADE);
    gSPSetGeometryMode(gfx++, G_LIGHTING | G_CULL_BACK);
    gSPEndDisplayList(gfx++);
    for (i = 0; i < 2; i++) if (worldList == gfxPool[i]) view.vertices = vtx - vertexPool[i];
    view.items = nItems;
    view.commands = gfx - worldList;
}

/* ---- the map ---- */

static u32 line_color(struct Line *l, s32 all) {
    struct Sector *a, *b;
    if (!l->known && !all) return 0;
    switch (l->special) {
        case 26: case 32: case 99: case 133: return 0x4080FFFF;
        case 28: case 33: case 134: case 135: return 0xFF3030FF;
        case 27: case 34: case 136: case 137: return 0xFFFF30FF;
        case 11: case 51: case 52: case 124: return 0x40FF60FF; /* the ways out */
    }
    if (l->sector[1] == 0xFFFF || l->sector[0] == 0xFFFF || l->flags & L_SECRET) return l->known ? 0xFFB040FF : 0x5868C0FF;
    a = &level.sectors[l->sector[0]];
    b = &level.sectors[l->sector[1]];
    if (l->flags & L_HIDE || (a->floor == b->floor && a->ceil == b->ceil)) return 0;
    return !l->known ? 0x404880FF : a->floor != b->floor ? 0xB07038FF : 0x808080FF;
}

static void map_corner(f32 x, f32 y, u32 color) {
    u32 *w = (u32 *) vtx++;
    w[0] = (s32) x << 16 | ((s32) y & 0xFFFF);
    w[1] = w[2] = 0;
    w[3] = color;
}

/* A list that draws the lines known so far, north is up, the player in the middle. Units: 1/16 of a pixel. To be called after draw_world, it goes into the same memory. */
Gfx *draw_map(s32 all) {
    const f32 scale = 16 / 32.0f, x0 = 160 * 16, y0 = 120 * 16;
    Vtx *vEnd = vertexPool[gGlobalTimer & 1] + VERTICES - 16;
    Gfx *gEnd = gfxPool[gGlobalTimer & 1] + COMMANDS - 64, *list = gfx;
    s32 i, k;
    gDPPipeSync(gfx++);
    gSPClearGeometryMode(gfx++, G_LIGHTING | G_CULL_BOTH | G_ZBUFFER);
    gDPSetCombineMode(gfx++, G_CC_SHADE, G_CC_SHADE);
    gDPSetRenderMode(gfx++, G_RM_XLU_SURF, G_RM_XLU_SURF2);
    for (i = 0; i < level.nLines && vtx < vEnd && gfx < gEnd; i++) {
        struct Line *l = &level.lines[i];
        u32 color = line_color(l, all);
        f32 ax, ay, bx, by, nx, ny;
        if (!color) continue;
        ax = (l->x - view.x) * scale, ay = (l->y - view.y) * scale;
        bx = ax + l->dx * scale, by = ay + l->dy * scale;
        if ((ax < -x0 && bx < -x0) || (ax > x0 && bx > x0) || (ay < -y0 && by < -y0) || (ay > y0 && by > y0)) continue;
        nx = -l->dy / l->length * 10, ny = l->dx / l->length * 10; /* a bit more than half a pixel to each side */
        ax += x0, bx += x0, ay += y0, by += y0;
        k = room(4);
        map_corner(ax + nx, ay + ny, color);
        map_corner(bx + nx, by + ny, color);
        map_corner(bx - nx, by - ny, color);
        map_corner(ax - nx, ay - ny, color);
        fan(k, 4);
    }
    k = room(3);
    map_corner(x0 + view.fx * 110, y0 + view.fy * 110, 0xFFFFFFFF);
    map_corner(x0 - view.fx * 70 - view.fy * 60, y0 - view.fy * 70 + view.fx * 60, 0xFFFFFFFF);
    map_corner(x0 - view.fx * 70 + view.fy * 60, y0 - view.fy * 70 - view.fx * 60, 0xFFFFFFFF);
    fan(k, 3);
    flush();
    gDPPipeSync(gfx++);
    gSPSetGeometryMode(gfx++, G_LIGHTING | G_CULL_BACK);
    gSPEndDisplayList(gfx++);
    return list;
}
