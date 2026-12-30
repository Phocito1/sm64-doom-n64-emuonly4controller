/* What moves and happens in a level: doors, lifts, floors, crushers, stairs, switches, lights, teleporters, exits. */
#include "play.h"

enum How { WALK = 1, USE = 2, SHOOT = 4, AGAIN = 8, FOES = 16, ONLY_FOES = 32, HERE = 64 /* the sector behind the line instead of the tag */ };
enum What { DOOR = 1, DOOR_STAY, DOOR_CLOSE, DOOR_CLOSE30, LIFT, LIFT_ALWAYS, LIFT_STOP, FLOOR_TO, CEIL_TO, CRUSH, CRUSH_STOP, LIGHT, BLINK, EXIT, EXIT_SECRET, TELEPORT, STAIRS, DONUT };
enum Goal { LOWEST = 1, HIGHEST, HIGHEST8, NEXT, LOW_CEIL, LOW_CEIL8, PLUS_TEX, PLUS24, PLUS32, PLUS512, HIGH_CEIL, TO_FLOOR, TO_FLOOR8 };
#define CHANGE 0x80
#define KEY(k) ((k) << 5)
#define FAST 1
#define SLOW 2

/* number of the special in the original maps: how it starts, what it does, goal or key, speed */
static const struct Special { u8 how, what, goal, speed; } specials[142] = {
    [1] = { USE | AGAIN | FOES | HERE, DOOR }, [26] = { USE | AGAIN | HERE, DOOR, KEY(1) }, [27] = { USE | AGAIN | HERE, DOOR, KEY(4) }, [28] = { USE | AGAIN | HERE, DOOR, KEY(2) },
    [31] = { USE | HERE, DOOR_STAY }, [32] = { USE | HERE, DOOR_STAY, KEY(1) }, [33] = { USE | HERE, DOOR_STAY, KEY(2) }, [34] = { USE | HERE, DOOR_STAY, KEY(4) },
    [117] = { USE | AGAIN | HERE, DOOR, 0, FAST }, [118] = { USE | HERE, DOOR_STAY, 0, FAST }, [46] = { SHOOT | AGAIN, DOOR_STAY },
    [2] = { WALK, DOOR_STAY }, [3] = { WALK, DOOR_CLOSE }, [4] = { WALK | FOES, DOOR }, [16] = { WALK, DOOR_CLOSE30 }, [42] = { USE | AGAIN, DOOR_CLOSE }, [61] = { USE | AGAIN, DOOR_STAY },
    [63] = { USE | AGAIN, DOOR }, [29] = { USE, DOOR }, [50] = { USE, DOOR_CLOSE }, [103] = { USE, DOOR_STAY }, [75] = { WALK | AGAIN, DOOR_CLOSE }, [76] = { WALK | AGAIN, DOOR_CLOSE30 },
    [86] = { WALK | AGAIN, DOOR_STAY }, [90] = { WALK | AGAIN, DOOR }, [105] = { WALK | AGAIN, DOOR, 0, FAST }, [106] = { WALK | AGAIN, DOOR_STAY, 0, FAST }, [107] = { WALK | AGAIN, DOOR_CLOSE, 0, FAST },
    [108] = { WALK, DOOR, 0, FAST }, [109] = { WALK, DOOR_STAY, 0, FAST }, [110] = { WALK, DOOR_CLOSE, 0, FAST }, [111] = { USE, DOOR, 0, FAST }, [112] = { USE, DOOR_STAY, 0, FAST },
    [113] = { USE, DOOR_CLOSE, 0, FAST }, [114] = { USE | AGAIN, DOOR, 0, FAST }, [115] = { USE | AGAIN, DOOR_STAY, 0, FAST }, [116] = { USE | AGAIN, DOOR_CLOSE, 0, FAST },
    [99] = { USE | AGAIN, DOOR_STAY, KEY(1), FAST }, [133] = { USE, DOOR_STAY, KEY(1), FAST }, [134] = { USE | AGAIN, DOOR_STAY, KEY(2), FAST }, [135] = { USE, DOOR_STAY, KEY(2), FAST },
    [136] = { USE | AGAIN, DOOR_STAY, KEY(4), FAST }, [137] = { USE, DOOR_STAY, KEY(4), FAST },
    [10] = { WALK | FOES, LIFT }, [21] = { USE, LIFT }, [62] = { USE | AGAIN, LIFT }, [88] = { WALK | AGAIN | FOES, LIFT }, [120] = { WALK | AGAIN, LIFT, 0, FAST }, [121] = { WALK, LIFT, 0, FAST },
    [122] = { USE, LIFT, 0, FAST }, [123] = { USE | AGAIN, LIFT, 0, FAST }, [53] = { WALK, LIFT_ALWAYS }, [87] = { WALK | AGAIN, LIFT_ALWAYS }, [54] = { WALK, LIFT_STOP }, [89] = { WALK | AGAIN, LIFT_STOP },
    [5] = { WALK, FLOOR_TO, LOW_CEIL }, [18] = { USE, FLOOR_TO, NEXT }, [19] = { WALK, FLOOR_TO, HIGHEST }, [20] = { USE, FLOOR_TO, NEXT | CHANGE, SLOW }, [22] = { WALK, FLOOR_TO, NEXT | CHANGE, SLOW },
    [23] = { USE, FLOOR_TO, LOWEST }, [24] = { SHOOT, FLOOR_TO, LOW_CEIL }, [30] = { WALK, FLOOR_TO, PLUS_TEX }, [36] = { WALK, FLOOR_TO, HIGHEST8, FAST }, [37] = { WALK, FLOOR_TO, LOWEST | CHANGE },
    [38] = { WALK, FLOOR_TO, LOWEST }, [45] = { USE | AGAIN, FLOOR_TO, HIGHEST }, [47] = { SHOOT, FLOOR_TO, NEXT | CHANGE, SLOW }, [55] = { USE, FLOOR_TO, LOW_CEIL8 }, [56] = { WALK, FLOOR_TO, LOW_CEIL8 },
    [58] = { WALK, FLOOR_TO, PLUS24 }, [59] = { WALK, FLOOR_TO, PLUS24 | CHANGE }, [60] = { USE | AGAIN, FLOOR_TO, LOWEST }, [64] = { USE | AGAIN, FLOOR_TO, LOW_CEIL }, [65] = { USE | AGAIN, FLOOR_TO, LOW_CEIL8 },
    [66] = { USE | AGAIN, FLOOR_TO, PLUS24 | CHANGE, SLOW }, [67] = { USE | AGAIN, FLOOR_TO, PLUS32 | CHANGE, SLOW }, [68] = { USE | AGAIN, FLOOR_TO, NEXT | CHANGE, SLOW }, [69] = { USE | AGAIN, FLOOR_TO, NEXT },
    [70] = { USE | AGAIN, FLOOR_TO, HIGHEST8, FAST }, [71] = { USE, FLOOR_TO, HIGHEST8, FAST }, [82] = { WALK | AGAIN, FLOOR_TO, LOWEST }, [83] = { WALK | AGAIN, FLOOR_TO, HIGHEST },
    [84] = { WALK | AGAIN, FLOOR_TO, LOWEST | CHANGE }, [91] = { WALK | AGAIN, FLOOR_TO, LOW_CEIL }, [92] = { WALK | AGAIN, FLOOR_TO, PLUS24 }, [93] = { WALK | AGAIN, FLOOR_TO, PLUS24 | CHANGE },
    [94] = { WALK | AGAIN, FLOOR_TO, LOW_CEIL8 }, [95] = { WALK | AGAIN, FLOOR_TO, NEXT | CHANGE, SLOW }, [96] = { WALK | AGAIN, FLOOR_TO, PLUS_TEX }, [98] = { WALK | AGAIN, FLOOR_TO, HIGHEST8, FAST },
    [101] = { USE, FLOOR_TO, LOW_CEIL }, [102] = { USE, FLOOR_TO, HIGHEST }, [14] = { USE, FLOOR_TO, PLUS32 | CHANGE, SLOW }, [15] = { USE, FLOOR_TO, PLUS24 | CHANGE, SLOW }, [119] = { WALK, FLOOR_TO, NEXT },
    [128] = { WALK | AGAIN, FLOOR_TO, NEXT }, [129] = { WALK | AGAIN, FLOOR_TO, NEXT, FAST }, [130] = { WALK, FLOOR_TO, NEXT, FAST }, [131] = { USE, FLOOR_TO, NEXT, FAST }, [132] = { USE | AGAIN, FLOOR_TO, NEXT, FAST },
    [140] = { USE, FLOOR_TO, PLUS512 },
    [40] = { WALK, CEIL_TO, HIGH_CEIL }, [41] = { USE, CEIL_TO, TO_FLOOR }, [43] = { USE | AGAIN, CEIL_TO, TO_FLOOR }, [44] = { WALK, CEIL_TO, TO_FLOOR8 }, [72] = { WALK | AGAIN, CEIL_TO, TO_FLOOR8 },
    [49] = { USE, CRUSH }, [6] = { WALK, CRUSH, 0, FAST }, [25] = { WALK, CRUSH }, [73] = { WALK | AGAIN, CRUSH }, [77] = { WALK | AGAIN, CRUSH, 0, FAST }, [141] = { WALK, CRUSH }, [57] = { WALK, CRUSH_STOP },
    [74] = { WALK | AGAIN, CRUSH_STOP },
    [12] = { WALK, LIGHT, 1 }, [13] = { WALK, LIGHT, 255 }, [35] = { WALK, LIGHT, 35 }, [17] = { WALK, BLINK }, [79] = { WALK | AGAIN, LIGHT, 35 }, [80] = { WALK | AGAIN, LIGHT, 1 }, [81] = { WALK | AGAIN, LIGHT, 255 },
    [104] = { WALK, LIGHT, 0 }, [138] = { USE | AGAIN, LIGHT, 255 }, [139] = { USE | AGAIN, LIGHT, 35 },
    [11] = { USE, EXIT }, [51] = { USE, EXIT_SECRET }, [52] = { WALK, EXIT }, [124] = { WALK, EXIT_SECRET },
    [39] = { WALK | FOES, TELEPORT }, [97] = { WALK | AGAIN | FOES, TELEPORT }, [125] = { WALK | ONLY_FOES, TELEPORT }, [126] = { WALK | AGAIN | ONLY_FOES, TELEPORT },
    [8] = { WALK, STAIRS, 8 }, [7] = { USE, STAIRS, 8 }, [100] = { WALK, STAIRS, 16, FAST }, [127] = { USE, STAIRS, 16, FAST }, [9] = { USE, DONUT },
};

#define SECONDS(x) ((s32) ((x) * 30))

struct Mover {
    struct Sector *s; /* NULL: free */
    f32 low, high, speed;
    s16 wait, time;
    u8 what, change, mat, special, fast, crush;
    s8 dir, before;
};
static struct Mover movers[160];

static struct { struct Line *line; s16 time; } pressed[16];
static s32 shootLines; /* how many lines of the level want to be shot */

/* ---- looking at the neighbours ---- */

static struct Sector *across(struct Sector *s, s32 i) {
    struct Line *l = &level.lines[level.sectorLines[s->line + i]];
    struct Sector *a, *b;
    if (l->sector[1] == 0xFFFF) return NULL;
    a = &level.sectors[l->sector[0]];
    b = &level.sectors[l->sector[1]];
    return a == s ? b : a;
}

static f32 find(struct Sector *s, u32 goal, struct Line *line) {
    f32 floor = s->floor, v;
    s32 i;
    switch (goal) {
        case PLUS24: return floor + 24 * UNIT;
        case PLUS32: return floor + 32 * UNIT;
        case PLUS512: return floor + 512 * UNIT;
        case PLUS_TEX: return floor + line->extra * 8 * UNIT;
        case TO_FLOOR: return floor;
        case TO_FLOOR8: return floor + 8 * UNIT;
    }
    v = goal == LOWEST ? floor : goal == HIGHEST || goal == HIGHEST8 || goal == HIGH_CEIL ? -32000 : 32000;
    for (i = 0; i < s->lines; i++) {
        struct Sector *o = across(s, i);
        if (!o || o == s) continue;
        switch (goal) {
            case LOWEST: v = min(v, o->floor); break;
            case HIGHEST: case HIGHEST8: v = max(v, o->floor); break;
            case NEXT: if (o->floor > floor) v = min(v, o->floor); break;
            case LOW_CEIL: case LOW_CEIL8: v = min(v, o->ceil); break;
            case HIGH_CEIL: v = max(v, o->ceil); break;
        }
    }
    if (v == 32000 || v == -32000) return goal == HIGH_CEIL ? s->ceil : floor;
    if (goal == HIGHEST8 && v != floor) v += 8 * UNIT;
    if (goal == LOW_CEIL || goal == LOW_CEIL8) v = min(v, s->ceil);
    if (goal == LOW_CEIL8) v -= 8 * UNIT;
    return v;
}

/* ---- movers ---- */

static struct Mover *mover(struct Sector *s, u32 what, f32 speed) {
    s32 i;
    if (s->mover) return NULL;
    for (i = 0; i < ARRAY_COUNT(movers); i++) {
        struct Mover *m = &movers[i];
        if (!m->s) {
            bzero(m, sizeof(*m));
            m->s = s;
            m->what = what;
            m->speed = speed;
            s->mover = m;
            return m;
        }
    }
    return NULL;
}

static void done(struct Mover *m) {
    m->s->mover = NULL;
    m->s = NULL;
}

static void door_sound(struct Mover *m, s32 open) {
    sound_at(m->fast ? (open ? SOUND_GENERAL_STAR_DOOR_OPEN : SOUND_GENERAL_STAR_DOOR_CLOSE) : open ? SOUND_GENERAL_OPEN_IRON_DOOR : SOUND_GENERAL_CLOSE_IRON_DOOR, m->s->x, m->s->y, m->s->floor + 100);
}

static s32 start_door(struct Sector *s, u32 what, u32 fast) {
    struct Mover *m = mover(s, what, fast ? 28 : 8);
    if (!m) return FALSE;
    m->fast = fast;
    m->low = s->floor;
    m->high = find(s, LOW_CEIL, NULL);
    if (what == DOOR_CLOSE || what == DOOR_CLOSE30) {
        m->high = s->ceil;
        m->dir = -1;
    } else {
        s32 i;
        m->high = 32000;
        for (i = 0; i < s->lines; i++) {
            struct Sector *o = across(s, i);
            if (o && o != s) m->high = min(m->high, o->ceil);
        }
        m->high -= 4 * UNIT;
        m->dir = 1;
        if (m->high <= s->ceil && what == DOOR_STAY) {
            done(m);
            return FALSE;
        }
    }
    door_sound(m, m->dir > 0);
    return TRUE;
}

static s32 start(struct Sector *s, const struct Special *p, struct Line *line) {
    struct Mover *m;
    u32 goal = p->goal & 0x1F;
    f32 to;
    switch (p->what) {
        case DOOR: case DOOR_STAY: case DOOR_CLOSE: case DOOR_CLOSE30:
            return start_door(s, p->what, p->speed == FAST);
        case LIFT: case LIFT_ALWAYS:
            if (s->mover && s->mover->what == LIFT_ALWAYS && s->mover->dir == 0 && s->mover->time < 0) {
                s->mover->dir = s->mover->before;
                return TRUE;
            }
            if (!(m = mover(s, p->what, p->what == LIFT_ALWAYS ? 3.6f : p->speed == FAST ? 28 : 14))) return FALSE;
            m->low = find(s, LOWEST, NULL);
            m->high = p->what == LIFT_ALWAYS ? max(find(s, HIGHEST, NULL), s->floor) : s->floor;
            m->dir = -1;
            m->fast = p->speed == FAST;
            sound_at(SOUND_GENERAL_ELEVATOR_MOVE, s->x, s->y, s->floor);
            return TRUE;
        case FLOOR_TO:
            to = find(s, goal, line);
            if (!(m = mover(s, FLOOR_TO, p->speed == FAST ? 14 : p->speed == SLOW ? 1.8f : 3.6f))) return FALSE;
            m->low = m->high = to;
            m->crush = goal == LOW_CEIL8;
            m->dir = to > s->floor ? 1 : -1;
            if (p->goal & CHANGE) {
                struct Sector *model = &level.sectors[line->sector[0]];
                if (goal == LOWEST) { /* takes the look of the neighbour that it comes level with */
                    s32 i;
                    model = s;
                    for (i = 0; i < s->lines; i++) {
                        struct Sector *o = across(s, i);
                        if (o && o->floor == to) model = o;
                    }
                    m->change = TRUE;
                    m->mat = model->floorMat;
                    m->special = model->special;
                } else {
                    s->floorMat = model->floorMat;
                    if (goal == NEXT) s->special = 0;
                    else if (p->how & WALK) s->special = model->special;
                }
            }
            return TRUE;
        case CEIL_TO:
            if (!(m = mover(s, CEIL_TO, 3.6f))) return FALSE;
            m->low = m->high = find(s, goal, line);
            m->dir = m->high > s->ceil ? 1 : -1;
            return TRUE;
        case CRUSH:
            if (s->mover && s->mover->what == CRUSH && !s->mover->dir) {
                s->mover->dir = s->mover->before;
                return TRUE;
            }
            if (!(m = mover(s, CRUSH, p->speed == FAST ? 7.2f : 3.6f))) return FALSE;
            m->low = s->floor + 8 * UNIT;
            m->high = s->ceil;
            m->dir = -1;
            m->fast = p->speed == FAST;
            return TRUE;
        case LIFT_STOP: case CRUSH_STOP:
            if (s->mover && s->mover->what == (p->what == LIFT_STOP ? LIFT_ALWAYS : CRUSH) && (s->mover->dir || s->mover->time > 0)) {
                if (s->mover->dir) s->mover->before = s->mover->dir;
                s->mover->dir = 0;
                s->mover->time = -1;
            }
            return TRUE;
        case LIGHT:
            if (p->goal == 1 || p->goal == 0) {
                s32 i;
                u32 v = p->goal ? 0 : s->light;
                for (i = 0; i < s->lines; i++) {
                    struct Sector *o = across(s, i);
                    if (o) v = p->goal ? max(v, o->light) : min(v, o->light);
                }
                s->light = v;
            } else {
                s->light = p->goal;
            }
            s->lightNow = s->light;
            return TRUE;
        case BLINK:
            s->special = 3;
            return TRUE;
    }
    return FALSE;
}

/* neighbouring sectors with the same floor rise one after the other */
static s32 stairs(struct Sector *s, const struct Special *p) {
    f32 height = s->floor;
    u32 mat = s->floorMat;
    s32 i, any = FALSE;
    for (;;) {
        struct Mover *m = mover(s, FLOOR_TO, p->speed == FAST ? 14 : 1.2f);
        struct Sector *next = NULL;
        if (!m) return any;
        any = TRUE;
        height += p->goal * UNIT;
        m->low = m->high = height;
        m->dir = 1;
        for (i = 0; i < s->lines && !next; i++) {
            struct Line *l = &level.lines[level.sectorLines[s->line + i]];
            if (l->sector[1] == 0xFFFF || &level.sectors[l->sector[0]] != s) continue;
            next = &level.sectors[l->sector[1]];
            if (next->floorMat != mat || next->mover) next = NULL;
        }
        if (!next) return TRUE;
        s = next;
    }
}

/* a pillar sinks and the ring around it rises */
static s32 donut(struct Sector *s) {
    struct Sector *ring = across(s, 0), *outside = NULL;
    struct Mover *m;
    s32 i;
    if (!ring) return FALSE;
    for (i = 0; i < ring->lines && !outside; i++) {
        outside = across(ring, i);
        if (outside == s) outside = NULL;
    }
    if (!outside) return FALSE;
    if ((m = mover(ring, FLOOR_TO, 1.8f))) {
        m->low = m->high = outside->floor;
        m->dir = 1;
        m->change = TRUE;
        m->mat = outside->floorMat;
        m->special = 0;
    }
    if ((m = mover(s, FLOOR_TO, 1.8f))) m->low = m->high = outside->floor, m->dir = -1;
    return TRUE;
}

static void press(struct Line *l, s32 again) {
    s32 i;
    sound_at(SOUND_GENERAL_ACTIVATE_CAP_SWITCH, l->x + l->dx / 2, l->y + l->dy / 2, player.body.z);
    if (!again) {
        l->pressed = TRUE;
        return;
    }
    for (i = 0; i < ARRAY_COUNT(pressed); i++) {
        if (!pressed[i].line || pressed[i].line == l) {
            l->pressed = TRUE;
            pressed[i].line = l;
            pressed[i].time = SECONDS(1);
            return;
        }
    }
}

/* how: WALK, USE or SHOOT. mob: NULL for the player. -> TRUE if something happened */
s32 trigger(struct Line *l, u32 how, struct Mob *mob, f32 side) {
    const struct Special *p;
    s32 i, any = FALSE;
    if (!l->special || l->special >= ARRAY_COUNT(specials)) return FALSE;
    p = &specials[l->special];
    if (!(p->how & how)) return FALSE;
    if (mob && how != SHOOT && !(p->how & (FOES | ONLY_FOES))) return FALSE;
    if (!mob && p->how & ONLY_FOES) return FALSE;
    if (mob && (how == USE ? l->flags & L_SECRET : how == SHOOT && l->special != 46)) return FALSE; /* they do not give secrets away */
    if (how == USE && side < 0) return FALSE;
    if (p->what <= DOOR_CLOSE30 && p->goal) { /* locked */
        u32 key = p->goal >> 5;
        if (mob) return FALSE;
        if (!(player.keys & key)) {
            message(key == 1 ? "YOU NEED THE BLUE KEY" : key == 2 ? "YOU NEED THE RED KEY" : "YOU NEED THE YELLOW KEY");
            sound_here(SOUND_MENU_CAMERA_BUZZ);
            return TRUE;
        }
    }
    if (p->how & HERE) {
        struct Sector *s;
        if (l->sector[1] == 0xFFFF) return FALSE;
        s = &level.sectors[l->sector[1]];
        if (s->mover) { /* a door that is on its way turns around */
            struct Mover *m = s->mover;
            if (m->what != DOOR) return FALSE;
            if (m->dir < 0) m->dir = 1, door_sound(m, TRUE);
            else if (!mob) m->dir = -1, door_sound(m, FALSE);
            return TRUE;
        }
        any = start_door(s, p->what, p->speed == FAST);
        if (!(p->how & AGAIN)) l->special = 0;
        return any;
    }
    switch (p->what) {
        case EXIT: case EXIT_SECRET:
            if (mob) return FALSE;
            if (how == USE) press(l, FALSE);
            level_exit(p->what == EXIT_SECRET);
            l->special = 0;
            return TRUE;
        case TELEPORT:
            if (side < 0) return FALSE; /* only from the front, so that one can walk out again */
            any = teleport(l->tag, mob);
            break;
        default:
            if (!l->tag) return FALSE;
            for (i = 0; i < level.nSectors; i++) {
                struct Sector *s = &level.sectors[i];
                if (s->tag == l->tag) any |= p->what == STAIRS ? stairs(s, p) : p->what == DONUT ? donut(s) : start(s, p, l);
            }
    }
    if (any && how != WALK) press(l, p->how & AGAIN);
    if ((any || how == WALK) && !(p->how & AGAIN)) l->special = 0;
    return any;
}

/* after a move from x, y: lines with a special that lie across the way */
void cross_lines(struct Body *b, f32 x, f32 y, struct Mob *mob) {
    struct Line *near[64];
    f32 dx = b->x - x, dy = b->y - y;
    s32 n, i;
    if (dx == 0 && dy == 0) return;
    n = lines_near(b->x, b->y, absf(dx) + absf(dy) + 1, near, 64);
    for (i = 0; i < n; i++) {
        struct Line *l = near[i];
        f32 s0, s1, t;
        if (!l->special || l->special >= ARRAY_COUNT(specials) || !(specials[l->special].how & WALK)) continue;
        s0 = line_side(l, x, y);
        s1 = line_side(l, b->x, b->y);
        if ((s0 > 0) == (s1 > 0)) continue;
        t = s0 / (s0 - s1);
        t = (x + dx * t - l->x) * l->dx + (y + dy * t - l->y) * l->dy;
        if (t < 0 || t > l->length * l->length) continue;
        if (trigger(l, WALK, mob, s0) && (b->x != x + dx || b->y != y + dy)) return; /* it has teleported */
    }
}

/* a shot flies from x, y by dx, dy: every line across its way that wants to be shot, also steps and doors */
void shoot_lines(f32 x, f32 y, f32 dx, f32 dy, struct Mob *mob) {
    struct Line *near[64];
    s32 n, i;
    if (!shootLines) return;
    n = lines_near(x + dx / 2, y + dy / 2, max(absf(dx), absf(dy)) / 2 + 1, near, 64);
    for (i = 0; i < n; i++) {
        struct Line *l = near[i];
        f32 s0, s1, t;
        if (!l->special || l->special >= ARRAY_COUNT(specials) || !(specials[l->special].how & SHOOT)) continue;
        s0 = line_side(l, x, y);
        s1 = line_side(l, x + dx, y + dy);
        if ((s0 > 0) == (s1 > 0)) continue;
        t = s0 / (s0 - s1);
        t = (x + dx * t - l->x) * l->dx + (y + dy * t - l->y) * l->dy;
        if (t >= 0 && t <= l->length * l->length) trigger(l, SHOOT, mob, s0);
    }
}

/* the use button: the first line in reach */
void use_line(f32 x, f32 y, f32 fx, f32 fy, struct Mob *mob) {
    struct Line *near[64];
    f32 reach = 64 * UNIT, done = 0;
    s32 n = lines_near(x, y, reach, near, 64), i;
    for (;;) {
        struct Line *best = NULL;
        f32 bt = reach;
        for (i = 0; i < n; i++) {
            struct Line *l = near[i];
            f32 a = line_side(l, x, y), b = fx * l->dy - fy * l->dx, t, u;
            if (absf(b) < 0.001f) continue;
            t = -a / b;
            if (t <= done || t >= bt) continue;
            u = (x + fx * t - l->x) * l->dx + (y + fy * t - l->y) * l->dy;
            if (u < 0 || u > l->length * l->length) continue;
            bt = t;
            best = l;
        }
        if (!best) return;
        done = bt;
        if (best->special && best->special != 48 && specials[best->special].how & USE) {
            trigger(best, USE, mob, line_side(best, x, y));
            return;
        }
        if (!(best->flags & L_TWO) || min(level.sectors[best->sector[0]].ceil, level.sectors[best->sector[1]].ceil) <= max(level.sectors[best->sector[0]].floor, level.sectors[best->sector[1]].floor)) return;
    }
}

/* the death of the last boss: lowers or opens what waits for it */
void boss_dead(u32 tag, s32 door) {
    static const struct Special lower = { WALK, FLOOR_TO, LOWEST, 0 };
    s32 i;
    for (i = 0; i < level.nSectors; i++) {
        struct Sector *s = &level.sectors[i];
        if (tag && s->tag == tag) door ? start_door(s, DOOR_STAY, TRUE) : start(s, &lower, NULL);
    }
}

void world_start(void) {
    s32 i, k;
    bzero(movers, sizeof(movers));
    bzero(pressed, sizeof(pressed));
    shootLines = 0;
    for (i = 0; i < level.nLines; i++) if (level.lines[i].special < ARRAY_COUNT(specials) && specials[level.lines[i].special].how & SHOOT) shootLines++;
    for (i = 0; i < level.nSectors; i++) {
        struct Sector *s = &level.sectors[i];
        s->dark = s->light;
        for (k = 0; k < s->lines; k++) {
            struct Sector *o = across(s, k);
            if (o) s->dark = min(s->dark, o->light);
        }
        if (s->special == 9) game.secrets++;
    }
}

static void lights(void) {
    s32 i;
    u32 t = game.time;
    for (i = 0; i < level.nSectors; i++) {
        struct Sector *s = &level.sectors[i];
        u32 n = t + i * 37;
        s32 on;
        if (!s->special) continue;
        switch (s->special) {
            case 1: case 17:
                if (s->lightTime-- <= 0) {
                    s->lightNow = s->lightNow == s->light ? s->dark : s->light;
                    s->lightTime = s->lightNow == s->light ? (s->special == 17 ? 3 : random_u16() % 50) : 1 + random_u16() % 5;
                }
                continue;
            case 2: case 4: on = n % 17 < 4; break;
            case 3: on = n % 34 < 4; break;
            case 12: on = t % 34 < 4; break;
            case 13: on = t % 17 < 4; break;
            case 8: s->lightNow = s->dark + (s->light - s->dark) * (0.5f + 0.5f * sins(n * 0x500)); continue;
            default: continue;
        }
        s->lightNow = on ? s->light : s->dark == s->light ? 0 : s->dark;
    }
}

void world_update(void) {
    s32 i;
    for (i = 0; i < ARRAY_COUNT(movers); i++) {
        struct Mover *m = &movers[i];
        struct Sector *s = m->s;
        f32 *part, goal, old;
        s32 arrived;
        if (!s) continue;
        if (!m->dir) {
            if (m->time < 0 || --m->time) continue;
            m->dir = m->before; /* the direction that follows the wait */
            if (m->what <= DOOR_CLOSE30) door_sound(m, m->dir > 0);
            else sound_at(SOUND_GENERAL_ELEVATOR_MOVE, s->x, s->y, s->floor);
        }
        part = m->what == FLOOR_TO || m->what == LIFT || m->what == LIFT_ALWAYS ? &s->floor : &s->ceil;
        goal = m->dir > 0 ? m->high : m->low;
        old = *part;
        *part = m->dir > 0 ? min(old + m->speed, goal) : max(old - m->speed, goal);
        if ((part == &s->ceil) == (m->dir < 0) && squeeze(s, m->what == CRUSH || m->crush)) { /* somebody is in the way */
            if (m->what == CRUSH) {
                *part = max(old - m->speed / 8, goal); /* slowly, it hurts */
            } else {
                *part = old;
                if (m->what == DOOR || m->what == LIFT || m->what == LIFT_ALWAYS) m->dir = -m->dir;
                continue;
            }
        }
        arrived = *part == goal;
        if (!arrived) {
            s32 near = absf(s->x - player.body.x) + absf(s->y - player.body.y) < 3000;
            if (part == &s->floor && !(game.time & 7) && near) sound_at(SOUND_GENERAL_ELEVATOR_MOVE, s->x, s->y, s->floor);
            if (m->what == CRUSH && !(game.time & 15) && near) sound_at(SOUND_GENERAL_ELEVATOR_MOVE, s->x, s->y, s->floor + 150);
            continue;
        }
        switch (m->what) {
            case DOOR:
                if (m->dir > 0) m->dir = 0, m->before = -1, m->time = SECONDS(4.3f);
                else done(m);
                break;
            case DOOR_CLOSE30:
                if (m->dir < 0) m->dir = 0, m->before = 1, m->time = SECONDS(30);
                else done(m);
                break;
            case LIFT:
                if (m->dir < 0) m->dir = 0, m->before = 1, m->time = SECONDS(3);
                else done(m);
                break;
            case LIFT_ALWAYS:
                m->before = -m->dir;
                m->dir = 0;
                m->time = SECONDS(3);
                break;
            case CRUSH:
                if (m->dir < 0 && absf(s->x - player.body.x) + absf(s->y - player.body.y) < 3000) sound_at(SOUND_OBJ_THWOMP, s->x, s->y, s->floor + 100);
                m->dir = -m->dir;
                break;
            default:
                if (m->change) s->floorMat = m->mat, s->special = m->special;
                if (m->what == FLOOR_TO || m->what == CEIL_TO) sound_at(SOUND_GENERAL_UNKNOWN4_LOWPRIO, s->x, s->y, s->floor);
                done(m);
        }
    }
    for (i = 0; i < ARRAY_COUNT(pressed); i++) {
        if (pressed[i].line && --pressed[i].time == 0) {
            pressed[i].line->pressed = FALSE;
            pressed[i].line = NULL;
        }
    }
    lights();
}
