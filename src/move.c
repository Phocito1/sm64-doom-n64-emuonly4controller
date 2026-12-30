/* Collision with the level, through the BSP tree. Also takes the place of Mario 64's own floor, ceiling and wall search, so that its objects can live in our levels. */
#include "move.h"

static u32 mark;

f32 line_side(struct Line *l, f32 x, f32 y) {
    return (x - l->x) * l->dy - (y - l->y) * l->dx;
}

/* the last answer of lines_near: often the next question is the same */
static struct { f32 x, y, radius; s32 n; struct Line *line[64]; } kept = { .n = -1 };

void lines_forget(void) { kept.n = -1; }

s32 lines_near(f32 x, f32 y, f32 radius, struct Line **out, s32 most) {
    u16 stack[64];
    s32 top = 0, n = 0, i;
    if (kept.n >= 0 && kept.n <= most && x == kept.x && y == kept.y && radius == kept.radius) {
        for (i = 0; i < kept.n; i++) out[i] = kept.line[i];
        return kept.n;
    }
    mark++;
    stack[top++] = level.nNodes ? level.nNodes - 1 : 0x8000;
    while (top) {
        u32 c = stack[--top];
        while (!(c & 0x8000)) {
            struct Node *p = &level.nodes[c];
            f32 dx = p->dx, dy = p->dy, d = (x - p->x) * dy - (y - p->y) * dx, reach = radius * (absf(dx) + absf(dy));
            if (d > reach) c = p->child[0];
            else if (d < -reach) c = p->child[1];
            else stack[top++] = p->child[1], c = p->child[0];
        }
        {
            struct Sub *s = &level.subs[c & 0x7FFF];
            for (i = 0; i < s->segs; i++) {
                struct Line *l = &level.lines[level.segs[s->seg + i].line & 0x7FFF];
                if (l->mark == mark) continue;
                l->mark = mark;
                if (max(l->x, l->x + l->dx) < x - radius || min(l->x, l->x + l->dx) > x + radius || max(l->y, l->y + l->dy) < y - radius || min(l->y, l->y + l->dy) > y + radius) continue;
                if (n < most) out[n++] = l;
            }
        }
    }
    if (n < most && n <= ARRAY_COUNT(kept.line)) { /* nothing was cut off */
        for (i = 0; i < n; i++) kept.line[i] = out[i];
        kept.x = x, kept.y = y, kept.radius = radius, kept.n = n;
    }
    return n;
}

s32 body_blocked(struct Body *b, struct Line *l) {
    struct Sector *s, *o;
    f32 floor, ceil;
    if (!(l->flags & L_TWO)) return TRUE;
    if (l->flags & L_BLOCK) return TRUE;
    if (!b->player && l->flags & L_BLOCK_FOES) return TRUE;
    s = &level.sectors[l->sector[0]];
    o = &level.sectors[l->sector[1]];
    floor = max(s->floor, o->floor);
    ceil = min(s->ceil, o->ceil);
    if (ceil - floor < b->height || floor > b->z + b->step || ceil < b->z + b->height) return TRUE;
    if (b->noDrop && floor - min(s->floor, o->floor) > b->step) return TRUE;
    return FALSE;
}

/* floor and ceiling of everything that the body touches */
void body_place(struct Body *b) {
    struct Line *near[48];
    s32 n = lines_near(b->x, b->y, b->radius, near, 48), i, k;
    b->sector = sector_at(b->x, b->y);
    b->floor = b->sector->floor;
    b->ceil = b->sector->ceil;
    for (i = 0; i < n; i++) {
        struct Line *l = near[i];
        f32 t, dx, dy;
        if (!(l->flags & L_TWO)) continue;
        t = ((b->x - l->x) * l->dx + (b->y - l->y) * l->dy) / (l->length * l->length);
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        dx = b->x - l->x - l->dx * t;
        dy = b->y - l->y - l->dy * t;
        if (dx * dx + dy * dy >= b->radius * b->radius * 0.98f) continue;
        for (k = 0; k < 2; k++) {
            struct Sector *s = &level.sectors[l->sector[k]];
            if (s->floor > b->floor && s->floor <= b->z + b->step) b->floor = s->floor;
            if (s->ceil < b->ceil && s->ceil >= b->z + b->height) b->ceil = s->ceil;
        }
    }
}

static void push_out(struct Body *b, f32 oldX, f32 oldY) {
    struct Line *near[48];
    s32 n = lines_near(b->x, b->y, b->radius, near, 48), i, round, leaving = FALSE;
    for (round = 0; round < 3; round++) {
        s32 moved = FALSE;
        for (i = 0; i < n; i++) {
            struct Line *l = near[i];
            f32 t = ((b->x - l->x) * l->dx + (b->y - l->y) * l->dy) / (l->length * l->length), dx, dy, d, side;
            s32 middle = t > 0 && t < 1;
            t = t < 0 ? 0 : t > 1 ? 1 : t;
            dx = b->x - l->x - l->dx * t;
            dy = b->y - l->y - l->dy * t;
            d = dx * dx + dy * dy;
            if (d >= b->radius * b->radius || !body_blocked(b, l)) continue;
            d = sqrtf(d);
            side = line_side(l, oldX, oldY);
            if (middle) { /* away from the side that it came from, also when its middle is through already */
                f32 s = side < 0 ? -1 : 1, nx = l->dy / l->length * s, ny = -l->dx / l->length * s, depth = b->radius - (dx * nx + dy * ny);
                b->x += nx * depth;
                b->y += ny * depth;
                b->wallX = nx, b->wallY = ny;
            } else if (d > 0.01f) {
                b->x += dx / d * (b->radius - d);
                b->y += dy / d * (b->radius - d);
                b->wallX = dx / d, b->wallY = dy / d;
            }
            b->wall = l;
            moved = TRUE;
        }
        if (!moved) return;
    }
    /* still in a wall after three rounds: a corner that is too narrow */
    for (i = 0; i < n; i++) {
        struct Line *l = near[i];
        f32 t = ((b->x - l->x) * l->dx + (b->y - l->y) * l->dy) / (l->length * l->length), dx, dy;
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        dx = b->x - l->x - l->dx * t;
        dy = b->y - l->y - l->dy * t;
        if (dx * dx + dy * dy < b->radius * b->radius * 0.8f && body_blocked(b, l)) {
            f32 was = dx * dx + dy * dy;
            t = ((oldX - l->x) * l->dx + (oldY - l->y) * l->dy) / (l->length * l->length);
            t = t < 0 ? 0 : t > 1 ? 1 : t;
            dx = oldX - l->x - l->dx * t;
            dy = oldY - l->y - l->dy * t;
            if (was > dx * dx + dy * dy + 0.01f && (line_side(l, b->x, b->y) > 0) == (line_side(l, oldX, oldY) > 0)) { /* on its way out */
                leaving = TRUE;
                continue;
            }
            b->x = oldX;
            b->y = oldY;
            return;
        }
    }
    if (!leaving) return;
    for (i = 0; i < n; i++) { /* but not out through another wall */
        struct Line *l = near[i];
        f32 s0 = line_side(l, oldX, oldY), s1 = line_side(l, b->x, b->y), t;
        if ((s0 > 0) == (s1 > 0) || !body_blocked(b, l)) continue;
        t = s0 / (s0 - s1);
        t = (oldX + (b->x - oldX) * t - l->x) * l->dx + (oldY + (b->y - oldY) * t - l->y) * l->dy;
        if (t < 0 || t > l->length * l->length) continue;
        b->x = oldX;
        b->y = oldY;
        return;
    }
}

void body_move(struct Body *b, f32 dx, f32 dy) {
    f32 far = sqrtf(dx * dx + dy * dy);
    s32 steps = far / (b->radius * 0.6f) + 1, i;
    b->wall = NULL;
    for (i = 0; i < steps; i++) {
        f32 x = b->x, y = b->y;
        b->x += dx / steps;
        b->y += dy / steps;
        push_out(b, x, y);
        body_place(b);
        if (b->ground && !b->fly && b->floor > b->z) b->z = b->floor;
    }
}

/* The straight way from 0 to 1. Every leaf of the tree is a convex piece of one sector, so floor and ceiling decide about all lines with two sides. */
static struct { f32 x, y, z, dx, dy, dz, wall; struct Hit *hit; struct Line *last; } r; /* wall, last: the first solid line on the way so far. It can lie a few units behind the border of its leaf, because the corners of the leaves are rounded */

static s32 ray_leaf(struct Sub *sub, f32 t0, f32 t1) {
    struct Sector *s = &level.sectors[sub->sector];
    f32 z0 = r.z + r.dz * t0, z1, best = t1;
    s32 i, kind = 0;
    struct Line *line = NULL;
    for (i = 0; i < sub->segs; i++) { /* walls */
        struct Line *l = &level.lines[level.segs[sub->seg + i].line & 0x7FFF];
        f32 a, b, t, u;
        if (l->flags & L_TWO) continue;
        a = line_side(l, r.x, r.y);
        b = r.dx * l->dy - r.dy * l->dx;
        if (a < 0 || b >= 0) continue;
        t = -a / b;
        if (t >= r.wall) continue;
        u = ((r.x + r.dx * t - l->x) * l->dx + (r.y + r.dy * t - l->y) * l->dy);
        if (u < 0 || u > l->length * l->length) continue;
        r.wall = t;
        r.last = l;
    }
    if (r.wall <= t1) best = r.wall, kind = 1, line = r.last;
    if (z0 < s->floor || z0 > s->ceil) { /* came in below the floor: the step up was a wall */
        if (s->ceilMat == SKY && z0 > s->ceil) kind = 4;
        else kind = 1;
        best = t0;
        line = NULL;
    } else {
        z1 = r.z + r.dz * best;
        if (z1 < s->floor) best = (s->floor - r.z) / r.dz, kind = 2;
        else if (z1 > s->ceil) best = (s->ceil - r.z) / r.dz, kind = s->ceilMat == SKY ? 4 : 3;
    }
    if (!kind) return FALSE;
    r.hit->kind = kind;
    r.hit->t = best;
    r.hit->line = line;
    r.hit->sector = s;
    return TRUE;
}

static s32 ray_node(u32 n, f32 t0, f32 t1) {
    while (!(n & 0x8000)) {
        struct Node *p = &level.nodes[n];
        f32 a = (r.x + r.dx * t0 - p->x) * p->dy - (r.y + r.dy * t0 - p->y) * p->dx, b = (r.x + r.dx * t1 - p->x) * p->dy - (r.y + r.dy * t1 - p->y) * p->dx, t;
        if (a > 0 && b > 0) n = p->child[0];
        else if (a <= 0 && b <= 0) n = p->child[1];
        else {
            t = t0 + (t1 - t0) * a / (a - b);
            if (ray_node(p->child[a <= 0], t0, t)) return TRUE;
            t0 = t;
            n = p->child[a > 0];
        }
    }
    return ray_leaf(&level.subs[n & 0x7FFF], t0, t1);
}

s32 ray(f32 x0, f32 y0, f32 z0, f32 x1, f32 y1, f32 z1, struct Hit *hit) {
    s32 found;
    r.x = x0, r.y = y0, r.z = z0;
    r.dx = x1 - x0, r.dy = y1 - y0, r.dz = z1 - z0;
    r.hit = hit;
    r.wall = 2;
    hit->kind = 0;
    hit->t = 1;
    hit->line = NULL;
    hit->sector = NULL;
    found = ray_node(level.nNodes ? level.nNodes - 1 : 0x8000, 0, 1);
    if (!found && r.wall <= 1) hit->kind = 1, hit->t = r.wall, hit->line = r.last, hit->sector = sector_at(x0 + r.dx * r.wall, y0 + r.dy * r.wall), found = TRUE;
    hit->x = x0 + r.dx * hit->t;
    hit->y = y0 + r.dy * hit->t;
    hit->z = z0 + r.dz * hit->t;
    return found;
}

/* ---- for the objects of the game ---- */

static struct Surface surfaces[32];

static struct Surface *surface(f32 nx, f32 ny, f32 nz, f32 y) {
    static u32 next;
    struct Surface *s = &surfaces[next++ & 31];
    bzero(s, sizeof(*s));
    s->normal.x = nx;
    s->normal.y = ny;
    s->normal.z = nz;
    s->originOffset = -y * ny;
    s->lowerY = y - 5;
    s->upperY = y + 5;
    return s;
}

static f32 our_find_floor(f32 x, f32 y, f32 z, struct Surface **out) {
    f32 h = level.nSectors ? sector_at(x, -z)->floor : 0;
    *out = surface(0, 1, 0, h);
    return h;
}

static f32 our_find_ceil(f32 x, f32 y, f32 z, struct Surface **out) {
    f32 h = level.nSectors ? sector_at(x, -z)->ceil : 20000;
    *out = surface(0, -1, 0, h);
    return h;
}

static s32 our_find_walls(struct WallCollisionData *d) {
    struct Body b;
    bzero(&b, sizeof(b));
    b.radius = d->radius > 200 ? 200 : d->radius < 1 ? 1 : d->radius;
    b.x = d->x;
    b.y = -d->z;
    b.z = d->y + d->offsetY;
    b.height = 1;
    d->numWalls = 0;
    if (!level.nSectors) return 0;
    push_out(&b, b.x, b.y);
    if (b.wall) {
        d->x = b.x;
        d->z = -b.y;
        d->walls[0] = surface(b.wallX, 0, -b.wallY, 0);
        d->numWalls = 1;
    }
    return d->numWalls;
}

static void patch(void *old, void *new) {
    u32 *p = old;
    p[0] = 0x08000000 | ((u32) new >> 2 & 0x3FFFFFF);
    p[1] = 0;
    osWritebackDCache(p, 8);
    osInvalICache(p, 8);
}

void patch_engine(void) {
    patch(find_floor, our_find_floor);
    patch(find_ceil, our_find_ceil);
    patch(find_wall_collisions, our_find_walls);
}
