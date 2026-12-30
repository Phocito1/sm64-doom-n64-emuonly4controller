/* Creatures, shots, things to pick up, scenery. A mob lives in map coordinates; while it can be seen it wears an object of the game, which draws and animates it. */
#include "play.h"
#include "game/segment2.h"
#include "game/geo_misc.h"

struct Mob mobs[MOBS];
s32 mobsUsed;
static s32 objects, dropped; /* dropped: given back in this picture; the game frees them only in area_update_objects */
static struct Mob *lastShell; /* the one that can be heard */
static struct Mob *live[256]; /* E3M4 has 167 in reach on hard. Who is not in the list cannot be hit */
static s32 nLive;
static f32 farthest; /* foes are drawn up to here */
static s32 spares; /* this explosion does not hurt the player */
static struct Point eaten[16]; /* the mushrooms of this level that gave their life already: they come back after a lost life, but not the life */
s32 nEaten;
#define GRACE 120 /* frames to look round before the first shot falls */

static const u32 shellBhv[] = { 0x00080000, 0x08000000, 0x09000000 }; /* does nothing, everything is done here */

#define IS_FOE(kind) ((kind) >= T_TROOPER && (kind) <= T_BOSS_BOWSER)
#define IS_ITEM(kind) ((kind) >= T_W_TRIPLE && (kind) <= T_KEY_YELLOW)
#define IS_ALIVE(m) ((m)->state >= M_SLEEP && (m)->state <= M_HURT)
#define IS_EXTRA(kind) ((kind) == T_HEART_BIT || (kind) == T_ARMOR_BIT || (kind) == T_MUSHROOM || ((kind) >= T_P_STAR && (kind) <= T_P_LIGHT && (kind) != T_P_METAL)) /* what the tally counts: only what he can always take */
#define CHEST(m) ((m)->body.z + (m)->body.height * 0.6f)

static f32 chance(void) { return random_u16() * (1 / 65536.0f); }

static s16 heading(f32 dx, f32 dy) { return atan2s(dx, dy); }

static s16 turn_to(s16 from, s16 to, s16 most) {
    s16 d = to - from;
    return d > most ? from + most : d < -most ? from - most : to;
}

struct Mob *mob_new(u32 kind, f32 x, f32 y, f32 z, u32 state) {
    const struct Kinds *k = kinds[kind];
    struct Mob *m = NULL;
    s32 i;
    for (i = 0; i < MOBS && !m; i++) if (mobs[i].state == M_FREE && !mobs[i].obj) m = &mobs[i];
    if (!m) return NULL;
    if (m - mobs >= mobsUsed) mobsUsed = m - mobs + 1;
    bzero(m, sizeof(*m));
    m->kind = kind;
    m->k = k;
    m->state = state;
    m->scale = k->scale;
    m->squash = 1;
    m->anim = -1;
    m->health = k->health;
    m->body.x = x;
    m->body.y = y;
    m->body.z = z;
    m->body.radius = k->radius;
    m->body.height = k->height;
    m->body.step = STEP;
    m->body.fly = (k->look & LOOK_FLY) != 0;
    m->body.noDrop = !m->body.fly;
    m->body.sector = sector_at(x, y);
    m->body.floor = m->body.sector->floor;
    m->body.ceil = m->body.sector->ceil;
    m->side = random_u16() & 1 ? 1 : -1;
    return m;
}

void mobs_start(void) {
    s32 i;
    bzero(mobs, sizeof(mobs));
    mobsUsed = objects = nLive = 0;
    if (game.keep != KEEP_RETRY) nEaten = 0;
    farthest = 5000;
    for (i = 0; i < level.nSpawns; i++) {
        struct Spawn *s = &level.spawns[i];
        struct Mob *m;
        if (s->kind <= T_EXITPOINT || !(s->flags & 1 << game.skill) || !kinds[s->kind]->geo) continue;
        m = mob_new(s->kind, s->x, s->y, sector_at(s->x, s->y)->floor, IS_FOE(s->kind) ? M_SLEEP : IS_ITEM(s->kind) ? M_ITEM : M_SCENE);
        if (!m) continue;
        m->yaw = m->wish = s->angle * 0x2000;
        m->ambush = s->flags >> 3 & 1;
        m->age = i * 5;
        if (m->state == M_SLEEP) {
            game.foes++;
            body_place(&m->body);
            m->body.z = m->body.floor;
            m->body.ground = TRUE;
            if (m->body.fly) m->body.z += min(60, max(0, m->body.ceil - m->body.floor - m->body.height) / 2);
        }
        if (IS_EXTRA(s->kind)) game.items++;
    }
}

static void drop(struct Mob *m) {
    if (m->top) {
        obj_mark_for_deletion(m->top);
        m->top = NULL;
        objects--, dropped++;
    }
    if (m->obj) {
        obj_mark_for_deletion(m->obj);
        m->obj = NULL;
        objects--, dropped++;
    }
}

static void gone(struct Mob *m) {
    drop(m);
    m->state = M_FREE;
}

void puff(f32 x, f32 y, f32 z, f32 scale) {
    struct Mob *m = mob_new(T_FX_MIST, x, y, z, M_FX);
    if (m) m->scale = scale, m->time = 10;
}

/* ---- noise: spreads through open lines, and through one line at most that muffles it ---- */
void noise(void) {
    static u16 stack[512];
    static u32 last;
    s32 top = 0, i;
    if (game.time - last < 12 && last <= game.time) return;
    last = game.time;
    for (i = 0; i < level.nSectors; i++) level.sectors[i].heard = 0;
    player.body.sector->heard = 2;
    stack[top++] = player.body.sector - level.sectors;
    while (top) {
        struct Sector *s = &level.sectors[stack[--top]];
        for (i = 0; i < s->lines; i++) {
            struct Line *l = &level.lines[level.sectorLines[s->line + i]];
            struct Sector *o;
            s32 loud = s->heard;
            if (!(l->flags & L_TWO)) continue;
            o = &level.sectors[l->sector[0]];
            if (o == s) o = &level.sectors[l->sector[1]];
            if (min(o->ceil, s->ceil) <= max(o->floor, s->floor)) continue;
            if (l->flags & L_QUIET && --loud == 0) continue;
            if (o->heard >= loud || top >= 512) continue;
            o->heard = loud;
            stack[top++] = o - level.sectors;
        }
    }
}

/* ---- damage ---- */

/* some levels wait for the end of their boss */
static void last_of_its_kind(struct Mob *m) {
    s32 i;
    for (i = 0; i < mobsUsed; i++) if (mobs[i].kind == m->kind && IS_ALIVE(&mobs[i])) return;
    game_boss(m->kind);
}

static void die(struct Mob *m) {
    const struct Kinds *k = m->k;
    s32 i, coins;
    if (m->kind == T_BARREL) {
        gone(m);
        boom(m->body.x, m->body.y, min(m->body.z + 60, sector_at(m->body.x, m->body.y)->ceil - 10), 128 * UNIT, 110, m->friendly ? NULL : m);
        return;
    }
    m->state = M_DYING;
    m->time = m->kind >= T_BOSS_KING ? 90 : 14;
    if (k->death) sound_at(k->death, m->body.x, m->body.y, m->body.z);
    if (!m->friendly) game.foesDone++;
    coins = k->health / 30 + 1;
    if (coins > 12) coins = 12;
    for (i = 0; i < coins; i++) {
        struct Mob *c = mob_new(i % 5 == 4 ? T_COINS5 : T_COIN, m->body.x, m->body.y, m->body.z + 60, M_ITEM);
        if (!c) break;
        c->friendly = TRUE; /* does not count as an item of the level */
        c->body.vx = (chance() - 0.5f) * 22;
        c->body.vy = (chance() - 0.5f) * 22;
        c->body.vz = 18 + chance() * 18;
        c->time = 900;
    }
    if (m->kind == T_BRUTE) last_of_its_kind(m);
}

/* how much longer a foe waits that wakes in the first seconds: not all to the same frame */
static s32 grace(void) {
    return game.time < GRACE ? GRACE - game.time + random_u16() % 60 : 0;
}

void mob_hurt(struct Mob *m, s32 damage, struct Mob *by, f32 x, f32 y) {
    f32 dx = m->body.x - x, dy = m->body.y - y, d = sqrtf(dx * dx + dy * dy) + 1, push;
    if (m->kind == T_BARREL && m->state == M_SCENE) {
        m->health -= damage;
        if (m->health <= 0 && !m->time) m->time = by ? 5 : 9, m->foe = by; /* the fuse burns */
        return;
    }
    if (!IS_ALIVE(m)) return;
    m->health -= damage;
    m->squash = 0.9f; /* a short wobble: the hit counted */
    if (!by && m->k->health >= 300) player.rival = m, player.rivalTime = 120;
    push = damage * 60.0f / (m->k->health + 60);
    push = min(push, 26);
    m->body.vx += dx / d * push;
    m->body.vy += dy / d * push;
    if (m->health <= 0) {
        die(m);
        return;
    }
    if (by && by != m && by->kind != m->kind) m->foe = by; /* they fight each other too */
    else if (!by) m->foe = NULL;
    if (m->state == M_SLEEP) m->cool = 10 + grace();
    if (m->state != M_HURT && random_u16() % (m->k->health + 40) < damage * 4) {
        m->state = M_HURT;
        m->stage = 0; /* no longer rushing */
        m->time = 9;
        if (m->k->pain) sound_at(m->k->pain, m->body.x, m->body.y, m->body.z);
    } else if (m->state == M_SLEEP) {
        m->state = M_CHASE;
    }
}

/* everything in reach that nothing solid protects. by: the foe that is responsible, NULL for the player */
void boom(f32 x, f32 y, f32 z, f32 radius, s32 damage, struct Mob *by) {
    struct Mob *m = mob_new(T_FX_BOOM, x, y, z, M_FX);
    struct Hit h;
    f32 d;
    s32 i;
    if (m) m->time = 18;
    sound_at(SOUND_GENERAL2_BOBOMB_EXPLOSION, x, y, z);
    d = sqrtf(sqr(player.body.x - x) + sqr(player.body.y - y));
    if (d < 2500) player.shake = max(player.shake, (2500 - d) * 0.008f);
    for (i = 0; i < mobsUsed; i++) {
        m = &mobs[i];
        if (!IS_ALIVE(m) && !(m->kind == T_BARREL && m->state == M_SCENE)) continue;
        d = sqrtf(sqr(m->body.x - x) + sqr(m->body.y - y)) - m->body.radius;
        if (d > radius || m->body.z > z + radius || m->body.z + m->body.height < z - radius) continue;
        if (ray(x, y, z, m->body.x, m->body.y, CHEST(m), &h)) continue;
        d = d < 0 ? 0 : d;
        mob_hurt(m, damage * (1 - d / radius) + 1, by, x, y);
    }
    d = sqrtf(sqr(player.body.x - x) + sqr(player.body.y - y)) - player.body.radius;
    if (!spares && d < radius && player.body.z < z + radius && player.body.z + PLAYER_HEIGHT > z - radius && !ray(x, y, z, player.body.x, player.body.y, player.body.z + 90, &h)) player_hurt(damage * 0.6f * (1 - max(d, 0) / radius), x, y);
}

/* ---- shots ---- */

struct Mob *shoot(u32 kind, struct Mob *by, f32 x, f32 y, f32 z, f32 vx, f32 vy, f32 vz, s32 damage) {
    struct Mob *m = mob_new(kind, x, y, z, M_SHOT);
    if (!m) return NULL;
    m->foe = by;
    m->friendly = by == NULL;
    m->body.vx = vx;
    m->body.vy = vy;
    m->body.vz = vz;
    m->health = damage;
    m->yaw = heading(vx, vy);
    m->time = 150;
    if (kind == T_SHOT_SHELL) lastShell = m;
    return m;
}

static s32 shot_hits(struct Body *b, struct Mob *shot, f32 most, f32 *t) {
    /* closest point of the way to the axis of the body */
    struct Body *s = &shot->body;
    f32 dx = b->x - s->x, dy = b->y - s->y, v = s->vx * s->vx + s->vy * s->vy, at = v > 0.01f ? (dx * s->vx + dy * s->vy) / v : 0, reach = b->radius + s->radius, z;
    at = at < 0 ? 0 : at > most ? most : at;
    dx -= s->vx * at;
    dy -= s->vy * at;
    if (dx * dx + dy * dy > reach * reach) return FALSE;
    z = s->z + s->vz * at;
    if (z < b->z - s->radius || z > b->z + b->height + s->radius) return FALSE;
    *t = at;
    return TRUE;
}

static void let_go(struct Mob *m, f32 far);

/* The red shell: slides over the floor, goes up and down stairs, bounces off walls and off whom it does not finish, and can be caught */
#define SHELL_NOSE 30 /* it turns round so far before a wall */
static void update_shell(struct Mob *m) {
    static f32 place[3]; /* the sound engine looks at this again and again */
    struct Body *b = &m->body;
    struct Mob *target = NULL;
    struct Hit h;
    f32 best, t, dx = player.body.x - b->x, dy = player.body.y - b->y, speed = sqrtf(b->vx * b->vx + b->vy * b->vy) + 0.01f, reach = 1 + SHELL_NOSE / speed, nx, ny, d, x0 = b->x, y0 = b->y;
    s32 i, wall = FALSE;
    m->age++;
    if (--m->time <= 0) {
        puff(b->x, b->y, b->z, 1.5f);
        gone(m);
        return;
    }
    if ((m->age > 8 || (m->stage && b->vx * dx + b->vy * dy > 0)) && !player.dead && dx * dx + dy * dy < 100 * 100 && b->z < player.body.z + 100 && b->z > player.body.z - 60) { /* caught, but not on its way out */
        player.coins = max(player.coins, min(player.coins + 2, player.purse)); /* not coins(): that would heal him, and a wall would turn the purse into health */
        if (player.weapon == W_RED && m->age > 8) player.shotTime = max(player.shotTime, 22), player.cool = 0; /* not when he stands right before a wall */
        sound_here(SOUND_GENERAL_COIN);
        gone(m);
        return;
    }
    b->sector = sector_at(b->x, b->y);
    if (b->z > b->sector->floor + 20) b->vz -= 4;
    else b->z = b->sector->floor + 20, b->vz = 0;
    if (b->z + b->vz < b->sector->floor + 20) b->vz = b->sector->floor + 20 - b->z;
    ray(b->x, b->y, b->z, b->x + b->vx * reach, b->y + b->vy * reach, b->z + b->vz * reach, &h);
    best = 1;
    if (h.kind == 1) {
        d = max(h.t * reach - (reach - 1), 0);
        if (d < 1) best = d, wall = TRUE;
    } else if (h.kind == 2 && h.t * reach < 1) {
        best = h.t * reach; /* comes down on a higher floor: no farther in this picture, a wall may be behind it */
    }
    for (i = 0; i < nLive; i++) {
        struct Mob *o = live[i];
        if (o == m->foe || (!IS_ALIVE(o) && o->state != M_SCENE)) continue;
        if (shot_hits(&o->body, m, best, &t) && t <= best) best = t, target = o;
    }
    t = best + 0.05f + (wall && !target ? reach - 1 : 0); /* as far as the wall itself, not only to where it turns round */
    shoot_lines(b->x, b->y, b->vx * t, b->vy * t, NULL);
    b->x += b->vx * best;
    b->y += b->vy * best;
    b->z += b->vz * best;
    b->sector = sector_at(b->x, b->y);
    if (lastShell->state != M_SHOT || lastShell->kind != T_SHOT_SHELL) lastShell = m; /* the newest one is gone */
    if (m == lastShell) {
        dx = b->x - view.x, dy = b->y - view.y;
        place[0] = dx * view.fy - dy * view.fx, place[1] = b->z - view.z, place[2] = -(dx * view.fx + dy * view.fy);
        play_sound(SOUND_MOVING_TERRAIN_RIDING_SHELL + (SOUND_TERRAIN_STONE << 16), place);
    }
    if (m->age % 4 == 0) {
        struct Mob *s = mob_new(T_FX_SPARK, x0, y0, b->z + 10, M_FX);
        if (s) s->time = 12;
    }
    if (target) {
        mob_hurt(target, m->health, NULL, b->x - b->vx, b->y - b->vy);
        m->foe = target;
        if (target->kind == T_BARREL || (target->state >= M_SLEEP && target->state <= M_DYING)) { /* one after the other: higher and higher */
            sound_here(SOUND_MENU_COLLECT_RED_COIN + (min(m->volley, 7) << 16));
            if (++m->volley == 8) player.coins = max(player.coins, min(player.coins + 10, player.purse)), message("Eight in a row!"), sound_here(SOUND_GENERAL_COLLECT_1UP);
        }
        puff(b->x, b->y, b->z + 30, 1);
        if (!IS_ALIVE(target) && target->state != M_SCENE) return; /* through who is done for */
        nx = b->x - target->body.x, ny = b->y - target->body.y;
        t = sqrtf(nx * nx + ny * ny) + 0.01f;
        nx /= t, ny /= t;
        sound_at(SOUND_ACTION_BOUNCE_OFF_OBJECT, b->x, b->y, b->z);
    } else if (wall) {
        struct Line *l = h.line;
        if (!l && h.sector->floor - b->z + 20 <= STEP && h.sector->ceil - max(h.sector->floor, b->sector->floor) > 60) { /* a stair */
            b->z = h.sector->floor + 24;
            b->x += b->vx * (1 - best) * 0.5f, b->y += b->vy * (1 - best) * 0.5f;
            return;
        }
        if (!l) { /* the side of a step or of a door: which line was it? */
            struct Line *near[16];
            s32 n = lines_near(h.x, h.y, 12, near, 16);
            for (i = 0; i < n && !l; i++) if (near[i]->flags & L_TWO && absf(line_side(near[i], h.x, h.y)) < 12 * near[i]->length) l = near[i];
        }
        nx = l ? l->dy / l->length : -b->vx / speed;
        ny = l ? -l->dx / l->length : -b->vy / speed;
        m->foe = NULL;
        sound_at(SOUND_ACTION_BONK, b->x, b->y, b->z);
    } else {
        return;
    }
    d = b->vx * nx + b->vy * ny;
    if (target && d >= 0) return; /* already on its way out */
    if (++m->stage > 6) { /* or it would jump to and fro between a wall and a big one */
        puff(b->x, b->y, b->z, 1.5f);
        gone(m);
        return;
    }
    b->vx -= 2 * d * nx;
    b->vy -= 2 * d * ny;
    m->time -= 8;
}

/* ---- what Mario carries ---- */
#define IS_LIGHT(m) ((m)->k->health <= 60 && (m)->kind != T_SOUL)

static void let_go(struct Mob *m, f32 far) { /* it stands in front of him again */
    f32 dx = view.fx * far, dy = view.fy * far, t;
    s32 i;
    player.held = NULL;
    m->yaw = player.yaw + 0x8000;
    m->body.vx = m->body.vy = m->body.vz = 0;
    m->body.noDrop = FALSE; /* over an edge too, or it would stay where he stands and push him down */
    for (i = 0; i < 4; i++) { /* no room in front of him: beside him or behind him */
        m->body.x = player.body.x;
        m->body.y = player.body.y;
        m->body.z = player.body.z;
        body_move(&m->body, dx, dy);
        if (sqr(m->body.x - player.body.x) + sqr(m->body.y - player.body.y) > 0.7f * far * far) break;
        t = dx, dx = -dy, dy = t;
    }
    m->body.noDrop = !m->body.fly;
}

static struct Mob *putDown; /* whom a change of the weapon put down: not to be lifted again for 2 seconds, or a tap would set his time back */
static u32 putDownAt;

static void update_held(struct Mob *m) {
    s32 bomb = m->kind == T_BARREL, off = player.dead || game.exit || player.nextWeapon != W_GRAB;
    if (m->squash < 1) m->squash = min(m->squash + 0.05f, 1);
    if (bomb) play_sound(SOUND_AIR_BOBOMB_LIT_FUSE, gGlobalSoundSource);
    if (--m->time > 0 && !off) return;
    let_go(m, 110);
    if (off) putDown = m, putDownAt = game.time;
    if (bomb) {
        m->state = M_SCENE; /* and burns on */
        m->time = max(m->time, 1);
        return;
    }
    m->state = M_CHASE;
    m->cool = 20;
    if (!off) player_hurt(m->k->damage, m->body.x, m->body.y), message("It got away!");
}

static void update_thrown(struct Mob *m) {
    struct Body *b = &m->body;
    struct Mob *target = NULL;
    struct Hit h;
    f32 best, t, z = b->z + 40;
    s32 i;
    m->age++;
    b->vz -= 2.4f;
    ray(b->x, b->y, z, b->x + b->vx, b->y + b->vy, z + b->vz, &h);
    best = h.t;
    for (i = 0; i < nLive; i++) {
        struct Mob *o = live[i];
        if (!IS_ALIVE(o) && o->state != M_SCENE) continue;
        if (shot_hits(&o->body, m, best, &t) && t <= best) best = t, target = o;
    }
    b->x += b->vx * best;
    b->y += b->vy * best;
    b->sector = sector_at(b->x, b->y); /* also in the air: it is drawn only where this can be seen */
    b->z = max(b->z + b->vz * best, b->sector->floor);
    if (!target && !h.kind && --m->time > 0) return;
    if (target) mob_hurt(target, m->kind == T_BARREL ? 1 : 60, NULL, b->x - b->vx, b->y - b->vy);
    else b->x -= b->vx * 0.4f, b->y -= b->vy * 0.4f;
    if (m->kind != T_BARREL) sound_at(SOUND_ACTION_HIT, b->x, b->y, b->z), puff(b->x, b->y, b->z + 60, 2);
    b->sector = sector_at(b->x, b->y);
    b->vx = b->vy = b->vz = 0;
    die(m);
}

s32 grab(s32 bombs) {
    f32 dx, dy, dz, d, least = 1e9f, fx = view.fx, fy = view.fy, up = 10;
    static s32 told;
    struct Mob *m = player.held, *t;
    struct Hit h;
    s32 i, heavy = FALSE;
    if (m) {
        if ((t = aim_at(&dx, &dy, &dz, 4000))) {
            d = sqrtf(dx * dx + dy * dy) + 1;
            fx = dx / d, fy = dy / d;
            up = min(max(dz / d, -1), 1) * 75 + min(1.2f * d / 75, 30);
            up = min(up, sqrtf(4.8f * max(player.body.sector->ceil - view.z, 0))); /* not against the ceiling */
        }
        player.held = NULL;
        d = ray(view.x, view.y, view.z, view.x + fx * 60, view.y + fy * 60, view.z, &h) ? 0 : 50;
        m->body.x = view.x + fx * d, m->body.y = view.y + fy * d, m->body.z = view.z - 50;
        m->body.vx = fx * 75, m->body.vy = fy * 75, m->body.vz = up;
        m->body.radius = 36;
        m->state = M_THROWN;
        m->time = 90;
        m->age = 0;
        sound_here(SOUND_ACTION_THROW);
        sound_here(t && t->k->health >= 600 ? SOUND_MARIO_SO_LONGA_BOWSER : SOUND_MARIO_WAH2);
        noise();
        return 1;
    }
    for (i = 0; i < nLive; i++) {
        struct Mob *o = live[i];
        s32 bomb = bombs && o->kind == T_BARREL && o->state == M_SCENE;
        f32 x = o->body.x - view.x, y = o->body.y - view.y, ahead = x * view.fx + y * view.fy, side = absf(x * view.fy - y * view.fx);
        if (!bomb && !IS_ALIVE(o)) continue;
        if (o == putDown && game.time - putDownAt < 60) continue;
        if (ahead < 0 || ahead > 170 + o->body.radius || side > o->body.radius + 30 || o->body.z > player.body.z + 150 || o->body.z + o->body.height < player.body.z - 40) continue;
        if (ray(view.x, view.y, view.z, o->body.x, o->body.y, CHEST(o), &h)) continue;
        if (!bomb && !IS_LIGHT(o)) heavy |= o->kind != T_SOUL;
        else if (ahead + 2 * side < least) least = ahead + 2 * side, m = o;
    }
    if (!m) return heavy ? -1 : 0;
    if (m->kind == T_BARREL) m->friendly = TRUE, m->time = m->time ? m->time : 150; /* its fuse burns now, and the blast is his */
    else m->time = 120;
    if (m->kind != T_BARREL && m->k->pain) sound_at(m->k->pain, m->body.x, m->body.y, m->body.z);
    m->state = M_HELD;
    m->foe = NULL;
    m->stage = 0;
    m->squash = 0.8f;
    player.held = m;
    sound_here(SOUND_MARIO_HRMM);
    if (!told) message("Press Z again to throw!");
    told = TRUE;
    return 1;
}

static void update_shot(struct Mob *m) {
    struct Body *b = &m->body;
    struct Mob *target = NULL;
    struct Hit h;
    f32 best, t;
    s32 i, me = FALSE, bomb = m->kind == T_SHOT_BOMB || m->kind == T_FOE_BOMB, star = m->kind == T_SHOT_STAR;

    if (m->kind == T_SHOT_SHELL) {
        update_shell(m);
        return;
    }

    if (--m->time <= 0) {
        if (bomb) boom(b->x, b->y, b->z, 128 * UNIT, m->health, m->friendly ? NULL : m->foe);
        else puff(b->x, b->y, b->z, 1);
        gone(m);
        return;
    }
    if (bomb) b->vz -= 2.4f;
    ray(b->x, b->y, b->z, b->x + b->vx, b->y + b->vy, b->z + b->vz, &h);
    best = h.t;
    for (i = 0; i < nLive; i++) {
        struct Mob *o = live[i];
        if (o == m->foe || (!IS_ALIVE(o) && o->state != M_SCENE)) continue;
        if (shot_hits(&o->body, m, best, &t) && t <= best) best = t, target = o;
    }
    if (!m->friendly && shot_hits(&player.body, m, best, &t)) best = t, me = TRUE, target = NULL;
    shoot_lines(b->x, b->y, b->vx * (best + 0.05f), b->vy * (best + 0.05f), m->friendly ? NULL : m);
    b->x += b->vx * best;
    b->y += b->vy * best;
    b->z += b->vz * best;
    b->sector = sector_at(b->x, b->y);
    if (me && !bomb && player.held && player.held->kind != T_BARREL && b->vx * view.fx + b->vy * view.fy < 0) { /* what he carries takes the shot */
        struct Mob *o = player.held;
        o->health -= m->health;
        o->squash = 0.9f;
        sound_at(SOUND_ACTION_HIT, b->x, b->y, b->z);
        puff(b->x, b->y, b->z, 1);
        gone(m);
        if (o->health <= 0) let_go(o, 60), die(o);
        return;
    }
    if (me) {
        if (bomb) {
            s32 before = player.health;
            boom(b->x, b->y, b->z, 128 * UNIT, m->health, m->foe);
            if (player.health != before) player.hurtFrom = heading(-b->vx, -b->vy), player.hurtTime = 30;
        } else player_hurt(m->health, b->x - b->vx * 20, b->y - b->vy * 20), puff(b->x, b->y, b->z, 1); /* from where it flew, not from the side that it touched */
        gone(m);
        return;
    }
    if (target) {
        if (bomb) boom(b->x, b->y, b->z, 128 * UNIT, m->health, m->friendly ? NULL : m->foe);
        else mob_hurt(target, m->health, m->friendly ? NULL : m->foe, b->x - b->vx, b->y - b->vy);
        if (star) { /* goes through everything and takes all with it that is near */
            spares = TRUE;
            boom(b->x, b->y, b->z, 500, m->health / 2, NULL);
            spares = FALSE;
            if (!ray(b->x, b->y, b->z, b->x + b->vx * 0.5f, b->y + b->vy * 0.5f, b->z, &h)) b->x += b->vx * 0.5f, b->y += b->vy * 0.5f;
            m->foe = target;
            return;
        }
        if (!bomb) puff(b->x, b->y, b->z, 1);
        gone(m);
        return;
    }
    if (h.kind) {
        if (star) {
            spares = TRUE;
            boom(b->x - b->vx * 0.2f, b->y - b->vy * 0.2f, b->z, 700, m->health / 2, NULL);
            spares = FALSE;
        }
        if (h.kind == 2 && m->kind == T_SHOT_BOMB && m->stage < 2) { /* bob-ombs hop */
            m->stage++;
            b->vz = -b->vz * 0.45f;
            b->vx *= 0.7f;
            b->vy *= 0.7f;
            b->z += 2;
            return;
        }
        if (bomb) {
            b->x -= b->vx * 0.1f;
            b->y -= b->vy * 0.1f;
            boom(b->x, b->y, b->z, 128 * UNIT, m->health, m->friendly ? NULL : m->foe);
        } else if (h.kind != 4) {
            puff(b->x - b->vx * 0.05f, b->y - b->vy * 0.05f, b->z, 0.7f);
        }
        gone(m);
    }
}

/* ---- foes ---- */

static s32 sees(struct Mob *m, struct Body *t) {
    struct Hit h;
    return !ray(m->body.x, m->body.y, CHEST(m), t->x, t->y, t->z + t->height * 0.7f, &h);
}

/* Can it touch him? Not through a closed door or a thin wall. A ledge is no wall: the head looks over it */
static s32 touches(struct Mob *m, struct Body *t) {
    struct Hit h;
    return sees(m, t) || !ray(m->body.x, m->body.y, m->body.z + m->body.height, t->x, t->y, t->z + t->height * 0.7f, &h);
}

static void fire(struct Mob *m, struct Body *t) {
    const struct Kinds *k = m->k;
    f32 dx = t->x - m->body.x, dy = t->y - m->body.y, d = sqrtf(dx * dx + dy * dy) + 1, z = CHEST(m), dz = t->z + t->height * 0.6f - z, speed;
    s32 n = k->attack == ATT_FAN ? 5 : m->kind == T_GUNNER && k->shot == T_FOE_PELLET ? 3 : 1, i, bomb = k->shot == T_FOE_BOMB;
    if (k->fire) sound_at(k->fire, m->body.x, m->body.y, z);
    if (k->attack == ATT_RUSH) {
        speed = 46;
        m->body.vx = dx / d * speed;
        m->body.vy = dy / d * speed;
        m->body.vz = dz / d * speed;
        m->stage = 1;
        m->time = 24;
        return;
    }
    speed = kinds[k->shot]->speed * (0.85f + 0.15f * game.skill);
    if (m->foe == NULL && player.power[POWER_VANISH]) {
        f32 ox = dx;
        dx += (chance() - 0.5f) * dy;
        dy += (chance() - 0.5f) * ox;
    }
    for (i = 0; i < n; i++) {
        f32 off = (i - (n - 1) * 0.5f) * (n == 5 ? 0.16f : 0.06f) + (chance() - 0.5f) * (speed > 65 ? 0.1f : 0.03f), vx = (dx - dy * off) / d * speed, vy = (dy + dx * off) / d * speed, vz = dz / d * speed;
        if (bomb) vz += 1.2f * d / speed;
        shoot(k->shot, m, m->body.x + dx / d * m->body.radius * 0.8f, m->body.y + dy / d * m->body.radius * 0.8f, z, vx, vy, vz, n == 3 ? k->damage * 3 / 5 : k->damage); /* three pellets together a little more than one shot of the others */
    }
}

/* steps: 2 for a foe far away that only walks, which is moved every second frame */
static void update_foe(struct Mob *m, s32 steps) {
    const struct Kinds *k = m->k;
    struct Body *b = &m->body, *t;
    f32 dx, dy, d, oldX = b->x, oldY = b->y, speed = 0, mx, my;
    s32 near;

    if (m->foe && (!IS_ALIVE(m->foe) || m->foe->kind == T_BARREL)) m->foe = NULL;
    t = m->foe ? &m->foe->body : &player.body;
    dx = t->x - b->x;
    dy = t->y - b->y;
    d = sqrtf(dx * dx + dy * dy);
    m->age += steps;
    m->cool = max(m->cool - steps, 0);
    if (m->squash < 1) m->squash = min(m->squash + 0.05f, 1);

    if (m->state == M_SLEEP) {
        if (!b->fly && (b->sector->mover || !b->ground)) b->z = b->sector->floor, b->ground = !b->sector->mover; /* and once more after the last step of the floor */
        if (m->age & 7 || player.dead) return;
        near = b->sector->heard && !m->ambush;
        if (!near && d < 7000 && (d < 500 || (s16) (heading(dx, dy) - m->yaw) * (s32) (s16) (heading(dx, dy) - m->yaw) < 0x4000 * 0x4000) && !(player.power[POWER_VANISH] && d > 900)) near = sees(m, t);
        if (!near) return;
        m->state = M_CHASE;
        m->cool = 15 + random_u16() % 30 + grace();
        if (k->wake) sound_at(k->wake, b->x, b->y, b->z);
        return;
    }
    near = d < b->radius + t->radius + 50 && t->z < b->z + b->height + 40 && t->z + t->height > b->z - 40;
    if (m->foe == NULL && player.dead) near = FALSE;
    if (near) near = touches(m, t);

    switch (m->state) {
        case M_HURT:
            if (--m->time <= 0) m->state = M_CHASE;
            break;
        case M_AIM:
            m->yaw = turn_to(m->yaw, heading(dx, dy), 0x900);
            if (m->stage) { /* rushing */
                m->time--;
                b->z += b->vz;
                if (near) {
                    if (m->foe) mob_hurt(m->foe, k->damage, m, b->x, b->y);
                    else player_hurt(k->damage, b->x, b->y);
                    m->time = 0;
                }
                if (m->time <= 0 || b->wall) m->stage = 0, m->state = M_CHASE, m->cool = 40, b->vx = b->vy = b->vz = 0;
                break;
            }
            if (--m->time <= 0) {
                fire(m, t);
                if (m->stage) break;
                if (k->attack >= ATT_THREE && ++m->volley < 3 && sees(m, t)) {
                    m->time = k->attack == ATT_THREE ? 12 : 9;
                } else {
                    m->detour = 0;
                    m->state = M_CHASE;
                    m->cool = 40 + random_u16() % (75 - game.skill * 22);
                }
            }
            break;
        case M_CHASE:
            speed = k->speed * (0.85f + 0.15f * game.skill);
            if (near && k->damage) {
                speed = 0;
                m->yaw = turn_to(m->yaw, heading(dx, dy), 0xC00);
                if (!m->cool) {
                    if (m->foe) mob_hurt(m->foe, k->damage, m, b->x, b->y);
                    else player_hurt(k->damage, b->x, b->y);
                    if (k->fire) sound_at(k->fire, b->x, b->y, b->z);
                    m->cool = 26;
                    m->animTime = 12;
                }
                break;
            }
            if (k->attack > ATT_TOUCH && !m->cool && (m->age & 3) < steps && d < k->range && !(m->foe == NULL && player.dead) && chance() < 0.5f && sees(m, t)) {
                m->state = M_AIM;
                m->time = min(k->windup, 30);
                m->volley = 0;
                m->detour = 0;
                break;
            }
            if (m->detour > 0) {
                m->detour -= steps;
            } else {
                m->wish = heading(dx, dy);
                if (b->wall) { /* along the wall for a while, now and then the other way */
                    s16 along = heading(-b->wallY, b->wallX);
                    if ((s16) (along - m->wish) * m->side < 0 ? random_u16() % 4 == 0 : random_u16() % 8 == 0) m->side = -m->side;
                    m->wish = m->side > 0 ? along : along + 0x8000;
                    m->wish += m->side * -0x600;
                    m->detour = 14 + random_u16() % 26;
                } else if (k->attack > ATT_TOUCH && d < 1100 && random_u16() % 24 == 0) { /* shooters do not come too close */
                    m->wish += m->side * 0x4800;
                    m->detour = 20;
                    m->side = -m->side;
                }
            }
            m->yaw = turn_to(m->yaw, m->wish, 0x700 * steps);
            speed *= steps;
            break;
    }
    mx = b->vx;
    my = b->vy;
    if (!m->stage) {
        b->vx *= 0.8f;
        b->vy *= 0.8f;
        if (speed) mx += coss(m->yaw) * speed, my += sins(m->yaw) * speed;
    }
    if (absf(mx) + absf(my) > 0.3f) {
        body_move(b, mx, my);
        cross_lines(b, oldX, oldY, m);
        if (b->wall && b->wall->special && m->state == M_CHASE && (m->age & 7) < steps) use_line(b->x, b->y, -b->wallX, -b->wallY, m);
        if (b->wall && m->detour > 6 && absf(b->x - oldX) + absf(b->y - oldY) < speed * 0.3f) m->detour = 0;
    } else {
        b->wall = NULL;
        if (b->sector->mover) body_place(b);
    }
    if (b->fly) {
        f32 want = t->z + t->height * 0.5f - b->height * 0.5f + sins(m->age * 0x500) * 40;
        if (!m->stage) b->z += (want > b->z ? 1 : -1) * min(absf(want - b->z) * 0.1f, 14);
        b->z = min(b->z, b->ceil - b->height);
        b->z = max(b->z, b->floor);
    } else if (b->z > b->floor + 1) {
        b->vz -= 4;
        b->z = max(b->z + b->vz, b->floor);
    } else {
        b->vz = 0;
        b->z = b->floor;
        b->ground = TRUE;
    }
}

/* foes do not stand in each other */
static void spread(void) {
    s32 i, k;
    for (i = game.time & 1; i < nLive; i += 2) {
        struct Mob *a = live[i];
        if (a->state < M_CHASE || a->state > M_HURT || absf(a->body.x - player.body.x) + absf(a->body.y - player.body.y) > 4000) continue; /* far away nobody sees it */
        for (k = 0; k < nLive; k++) {
            struct Mob *c = live[k];
            f32 dx = a->body.x - c->body.x, dy = a->body.y - c->body.y, reach = (a->body.radius + c->body.radius) * 0.9f, d;
            if (a == c || absf(dx) >= reach || absf(dy) >= reach) continue;
            if (absf(a->body.z - c->body.z) > max(a->body.height, c->body.height)) continue;
            d = sqrtf(dx * dx + dy * dy);
            if (d >= reach) continue;
            if (d < 1) dx = 1, d = 1;
            body_move(&a->body, dx / d * min(reach - d, 14), dy / d * min(reach - d, 14));
        }
    }
}

/* ---- what the player touches ---- */

static s32 more(s16 *what, s32 by, s32 most) {
    if (*what >= most) return FALSE;
    *what = min(*what + by, most);
    return TRUE;
}

static s32 coins(s32 n) {
    if (!more(&player.coins, n, player.purse) && (n >= 50 || player.health >= FULL)) return FALSE; /* the purse is full: small ones still heal, the big ones wait */
    more(&player.health, n > 9 ? 3 : 1, FULL); /* coins heal, as they always did */
    return TRUE;
}

/* a life, but only once for each mushroom: it lies there again after a lost life */
static s32 one_up(struct Mob *m) {
    s32 i;
    for (i = 0; i < nEaten; i++) if (eaten[i].x == (s16) m->body.x && eaten[i].y == (s16) m->body.y) return FALSE;
    if (nEaten == ARRAY_COUNT(eaten)) return FALSE;
    eaten[nEaten].x = m->body.x;
    eaten[nEaten++].y = m->body.y;
    game.lives++;
    return TRUE;
}

static void gun(u32 w, s32 n, const char *text) {
    if (!(player.owned & 1 << w)) sound_here(SOUND_MARIO_HERE_WE_GO);
    weapon_give(w);
    coins(n);
    message(text);
}

static s32 take(struct Mob *m) {
    s32 i = m->kind;
    switch (i) {
        case T_W_TRIPLE: gun(W_TRIPLE, 24, "Triple cannon! Three coins a shot."); break;
        case T_W_GATLING: gun(W_GATLING, 40, "Coin gatling! Spend it all."); break;
        case T_W_BOMBS: gun(W_BOMBS, 25, "Bob-omb cannon! Stand back."); break;
        case T_W_FIRE: gun(W_FIRE, 40, "Fire cannon! Hot, hot, hot!"); break;
        case T_W_SHELL: gun(W_SHELL, 0, "A spinning shell. Up close, and free."); break;
        case T_W_STAR: gun(W_STAR, 40, "The power star!"); break;
        case T_W_RED: gun(W_RED, 15, "A red shell! It bounces. Catch it!"); break;
        case T_W_GRAB: gun(W_GRAB, 0, "Throwing gloves! Press Z at a small foe."); break;
        case T_COIN: if (!coins(m->friendly ? 2 : 10)) return FALSE; break;
        case T_COINS4: if (!coins(12)) return FALSE; break;
        case T_COINS5: if (!coins(m->friendly ? 5 : 8)) return FALSE; break;
        case T_COINS10: if (!coins(50)) return FALSE; message("50 coins"); break;
        case T_COINS20: if (!coins(60)) return FALSE; message("60 coins"); break;
        case T_COINS60: if (!coins(120)) return FALSE; message("120 coins"); break;
        case T_PURSE: player.purse = 400; coins(60); message("A bigger purse: room for 400 coins"); break;
        case T_HEART_BIT: more(&player.health, 1, 200); break;
        case T_HEART_SMALL: if (!more(&player.health, 10, FULL)) return FALSE; message("A small heart"); break;
        case T_HEART: if (!more(&player.health, 25, FULL)) return FALSE; message("A big heart"); break;
        case T_MUSHROOM: more(&player.health, 100, 200); message(one_up(m) ? "1 up! And strong as two." : "Strong as two."); break;
        case T_ARMOR_BIT: more(&player.armor, 2, 200); break;
        case T_ARMOR: if (!more(&player.armor, 100, 100)) return FALSE; message("Mario's cap. Hits hurt less."); break;
        case T_ARMOR_BIG: if (!more(&player.armor, 200, 200)) return FALSE; message("The winged metal cap. Hits hurt much less."); break;
        case T_P_STAR: player.power[POWER_STAR] = 900; message("Nothing can hurt you!"); break;
        case T_P_VANISH: player.power[POWER_VANISH] = 1800; message("Vanish cap: they hardly see you"); break;
        case T_P_WING: player.power[POWER_WING] = 3600; more(&player.health, 100, FULL); message("Wing cap: strong fists, long jumps, hold A to glide"); break;
        case T_P_METAL: player.power[POWER_METAL] = 1800; message("Metal cap: walk through slime and lava"); break;
        case T_P_MAP: player.map |= 1; message("The map shows everything now. Press L"); break;
        case T_P_LIGHT: player.power[POWER_LIGHT] = 3600; message("Let there be light"); break;
        case T_KEY_BLUE: player.keys |= 1; message("The blue key"); break;
        case T_KEY_RED: player.keys |= 2; message("The red key"); break;
        case T_KEY_YELLOW: player.keys |= 4; message("The yellow key"); break;
        default: return FALSE;
    }
    if (i <= T_W_STAR) sound_here(SOUND_MENU_STAR_SOUND);
    else if (i <= T_PURSE) sound_here(i == T_COIN && m->friendly ? SOUND_GENERAL_COIN : SOUND_MENU_COLLECT_RED_COIN);
    else if (i == T_MUSHROOM) sound_here(SOUND_GENERAL_COLLECT_1UP);
    else if (i >= T_KEY_BLUE) sound_here(SOUND_GENERAL2_BOWSER_KEY);
    else if (i >= T_P_STAR) sound_here(SOUND_MARIO_YAHOO);
    else if (i >= T_ARMOR_BIT) sound_here(SOUND_MENU_EXIT_PIPE);
    else sound_here(SOUND_GENERAL_HEART_SPIN);
    player.flash = 4;
    return TRUE;
}
static void update_item(struct Mob *m) {
    struct Body *b = &m->body;
    f32 dx = player.body.x - b->x, dy = player.body.y - b->y;
    if (m->friendly) { /* a coin that flies out of a foe */
        if (b->vx || b->vy || b->vz) {
            f32 x = b->x, y = b->y;
            b->z += b->vz;
            b->vz -= 3;
            body_move(b, b->vx, b->vy);
            (void) x, (void) y;
            if (b->z < b->floor) {
                b->z = b->floor;
                b->vz = -b->vz * 0.5f;
                b->vx *= 0.6f;
                b->vy *= 0.6f;
                if (b->vz < 5) b->vx = b->vy = b->vz = 0;
            }
        } else {
            b->z = b->sector->floor; /* lies still and goes with a lift */
        }
        if (--m->time <= 0) {
            gone(m);
            return;
        }
    } else if (b->sector->mover || b->z != b->sector->floor) {
        b->z = b->sector->floor;
    }
    if (absf(dx) < 100 && absf(dy) < 100 && b->z < player.body.z + PLAYER_HEIGHT && b->z > player.body.z - 90 && !player.dead && (!m->friendly || m->time < 885)) {
        if (take(m)) {
            if (!m->friendly && IS_EXTRA(m->kind)) game.itemsDone++;
            gone(m);
        }
    }
}

void mobs_update(void) {
    s32 i;
    nLive = 0;
    for (i = 0; i < mobsUsed && nLive < ARRAY_COUNT(live); i++) {
        struct Mob *m = &mobs[i];
        if (!IS_ALIVE(m) && !(m->state == M_SCENE && m->k->look & LOOK_SOLID)) continue;
        if (m->state <= M_SLEEP && absf(m->body.x - player.body.x) + absf(m->body.y - player.body.y) > 6000) continue; /* out of play for now */
        live[nLive++] = m;
    }
    for (i = 0; i < mobsUsed; i++) {
        struct Mob *m = &mobs[i];
        switch (m->state) {
            case M_FREE: break;
            case M_ITEM: update_item(m); break;
            case M_SCENE:
                m->body.z = m->body.sector->floor;
                if (m->kind == T_BARREL && m->time) {
                    m->squash = 1 + (m->time & 2) * 0.06f;
                    if (--m->time == 0) die(m);
                }
                break;
            case M_SHOT: update_shot(m); break;
            case M_HELD: update_held(m); break;
            case M_THROWN: update_thrown(m); break;
            case M_FX: if (--m->time <= 0) gone(m); break;
            case M_DYING:
                m->body.vx *= 0.8f;
                m->body.vy *= 0.8f;
                body_move(&m->body, m->body.vx, m->body.vy);
                if (m->kind >= T_BOSS_KING) {
                    if (m->time % 12 == 0) boom(m->body.x + (chance() - 0.5f) * 300, m->body.y + (chance() - 0.5f) * 300, m->body.z + chance() * m->body.height, 10, 0, m);
                    m->squash = m->time / 90.0f;
                } else {
                    m->squash = max(0.12f, m->squash - 0.12f);
                    if (m->body.fly) m->body.z = max(m->body.z - 12, m->body.floor);
                }
                if (--m->time <= 0) {
                    puff(m->body.x, m->body.y, m->body.z + 40, 2.5f);
                    if (m->kind >= T_BOSS_KING) last_of_its_kind(m);
                    gone(m);
                }
                break;
            default:
                if (m->state == M_CHASE && !m->stage && !m->foe && !m->body.sector->mover && (m->body.fly || m->body.z <= m->body.floor + 1) && absf(m->body.vx) + absf(m->body.vy) < 1 &&
                    absf(m->body.x - player.body.x) + absf(m->body.y - player.body.y) > 2500) { /* far away and only walking: every second frame, two steps at once. This is what big fights cost most */
                    if ((game.time + i) & 1) update_foe(m, 2);
                } else {
                    update_foe(m, 1);
                }
        }
    }
    spread();
    /* the player against bodies */
    for (i = 0; i < nLive; i++) {
        struct Mob *m = live[i];
        struct Body *b = &player.body;
        f32 dx = b->x - m->body.x, dy = b->y - m->body.y, reach = b->radius + m->body.radius, d, top = m->body.z + m->body.height;
        if (m->state == M_DYING || absf(dx) >= reach || absf(dy) >= reach) continue;
        d = sqrtf(dx * dx + dy * dy);
        if (d >= reach || b->z >= top || b->z + b->height <= m->body.z) continue;
        if (b->vz < -4 && b->z > top - 70 - m->body.height * 0.3f && IS_ALIVE(m) && m->kind < T_BOSS_KING) { /* a jump on the head */
            b->vz = gControllers[0].buttonDown & A_BUTTON ? 44 : 30;
            b->ground = FALSE;
            mob_hurt(m, 50, NULL, b->x, b->y);
            sound_at(SOUND_OBJ_STOMPED, m->body.x, m->body.y, m->body.z);
            continue;
        }
        if (d < 1) dx = 1, d = 1;
        body_move(b, dx / d * (reach - d), dy / d * (reach - d));
    }
}

/* ---- movers and bodies ---- */

static s32 stuck(struct Body *b, struct Sector *s) {
    struct Body c = *b;
    if (c.sector != s) { /* only a part of it may stand on s: does the edge of s lift it into its own ceiling? */
        struct Line *near[48];
        s32 n, i, on = FALSE;
        if (s->floor > c.z + c.step || s->floor + c.height <= c.sector->ceil || absf(c.z - s->floor) > c.step) return FALSE;
        n = lines_near(c.x, c.y, c.radius, near, 48);
        for (i = 0; i < n && !on; i++) {
            struct Line *l = near[i];
            f32 t, dx, dy;
            if (!(l->flags & L_TWO) || (&level.sectors[l->sector[0]] != s && &level.sectors[l->sector[1]] != s)) continue;
            t = ((c.x - l->x) * l->dx + (c.y - l->y) * l->dy) / (l->length * l->length);
            t = t < 0 ? 0 : t > 1 ? 1 : t;
            dx = c.x - l->x - l->dx * t;
            dy = c.y - l->y - l->dy * t;
            on = dx * dx + dy * dy < c.radius * c.radius * 0.98f;
        }
        return on;
    }
    c.z = max(c.z, s->floor);
    body_place(&c);
    return min(c.ceil, s->ceil) - max(c.floor, s->floor) < c.height;
}

/* is somebody caught between floor and ceiling of s? */
s32 squeeze(struct Sector *s, s32 crush) {
    s32 i, any = FALSE;
    if (stuck(&player.body, s)) {
        any = TRUE;
        if (crush && !(game.time & 3)) player_hurt(8, player.body.x, player.body.y);
    }
    for (i = 0; i < nLive; i++) {
        if (IS_ALIVE(live[i]) && stuck(&live[i]->body, s)) {
            any = TRUE;
            if (crush && !(game.time & 3)) mob_hurt(live[i], 10, NULL, live[i]->body.x, live[i]->body.y);
        }
    }
    return any;
}

s32 teleport(u32 tag, struct Mob *mob) {
    s32 i, k;
    for (i = 0; i < level.nSpawns; i++) {
        struct Spawn *s = &level.spawns[i];
        struct Body *b = mob ? &mob->body : &player.body;
        if (s->kind != T_EXITPOINT || sector_at(s->x, s->y)->tag != tag) continue;
        puff(b->x, b->y, b->z + 60, 3);
        for (k = 0; k < mobsUsed; k++) {
            struct Mob *m = &mobs[k];
            if (m == mob || !IS_ALIVE(m) || absf(m->body.x - s->x) > m->body.radius + b->radius || absf(m->body.y - s->y) > m->body.radius + b->radius) continue;
            if (mob) return FALSE;
            mob_hurt(m, 9999, NULL, s->x, s->y);
        }
        b->x = s->x;
        b->y = s->y;
        b->z = sector_at(b->x, b->y)->floor;
        body_place(b);
        b->z = b->floor;
        b->vx = b->vy = b->vz = 0;
        if (mob) {
            mob->yaw = s->angle * 0x2000;
        } else {
            player.yaw = s->angle * 0x2000;
            player.flash = 12;
        }
        puff(b->x + coss(s->angle * 0x2000) * 60, b->y + sins(s->angle * 0x2000) * 60, b->z + 80, 3);
        sound_at(SOUND_ACTION_TELEPORT, b->x, b->y, b->z);
        return TRUE;
    }
    return FALSE;
}

/* ---- the objects that draw them ---- */

s32 modelsMost = 16; /* about so many creatures are drawn at most, the nearest ones. But always those up to NEAR and those that aim at somebody */
#define NEAR 2500
static f32 far_from(struct Mob *m) { return absf(m->body.x - view.x) + absf(m->body.y - view.y); }

static s32 visible(struct Mob *m) {
    f32 d = far_from(m), r = m->body.radius;
    s32 foe = IS_FOE(m->kind);
    if (d > (foe ? m->recent ? 10000 : farthest : m->state == M_SCENE ? 9000 : 6500) || !in_sight(m->body.x, m->body.y, r + 30)) return FALSE;
    if (seen(m->body.sector) || d < 300) return TRUE;
    if (r < 60) return FALSE;
    return seen(sector_at(m->body.x + view.fy * r, m->body.y - view.fx * r)) || seen(sector_at(m->body.x - view.fy * r, m->body.y + view.fx * r));
}

/* finds the distance up to which foes are drawn, from how many were too many or too few in the last picture */
static void choose(s32 count) {
    if (count > modelsMost) farthest *= 0.9f;
    else if (count < modelsMost - 3) farthest = min(farthest * 1.06f, 10000);
    if (farthest < NEAR) farthest = modelsMost ? NEAR : 0;
}
static struct Object *dress(u32 geo, u32 look) {
    struct Object *o;
    if (objects + dropped >= 220) return NULL;
    o = spawn_object_at_origin(&gMacroObjectDefaultParent, 0, geo, (void *) ((u32) shellBhv & 0x1FFFFFFF)); /* as an address of segment 0 */
    o->header.gfx.areaIndex = o->header.gfx.activeAreaIndex = 1;
    if (look & LOOK_BILLBOARD) o->header.gfx.node.flags |= GRAPH_RENDER_BILLBOARD;
    o->oOpacity = 255;
    objects++;
    return o;
}

static void place(struct Object *o, f32 x, f32 y, f32 z, s16 yaw, f32 wide, f32 tall) {
    struct GraphNodeObject *g = &o->header.gfx;
    g->pos[0] = o->oPosX = x;
    g->pos[1] = o->oPosY = z;
    g->pos[2] = o->oPosZ = -y;
    g->angle[1] = yaw;
    g->scale[0] = g->scale[2] = wide;
    g->scale[1] = tall;
}

/* lets every mob that can be seen appear as an object of the game */
void mobs_show(void) {
    s32 i, drawn = 0;
    for (i = 0; i < mobsUsed; i++) {
        struct Mob *m = &mobs[i];
        const struct Kinds *k = m->k;
        struct Object *o;
        f32 z, wide;
        s32 anim, turn = gGlobalTimer;
        if (m->state == M_FREE) continue;
        if (m->state == M_AIM) m->recent = 45; /* nobody is shot at by what is not drawn */
        else if (m->recent) m->recent--;
        if (m->state != M_HELD && !visible(m)) {
            if (m->obj) {
                m->obj->header.gfx.node.flags |= GRAPH_RENDER_INVISIBLE;
                if (m->top) m->top->header.gfx.node.flags |= GRAPH_RENDER_INVISIBLE;
                if (++m->hidden > 60) drop(m);
            }
            continue;
        }
        if (!m->obj) {
            if (!(m->obj = dress(k->geo, k->look))) continue;
            if (k->topGeo) m->top = dress(k->topGeo, k->topLook);
            m->anim = -1;
            if (k->look & LOOK_SNUFIT) {
                m->obj->oSnufitBodyScale = 1000;
                m->obj->oSnufitYOffset = -32;
                m->obj->oSnufitZOffset = 180;
            }
        }
        o = m->obj;
        if (IS_FOE(m->kind) && far_from(m) <= farthest) drawn += max(k->weight, 1); /* a far one that aims must not hide the near ones */
        m->hidden = 0;
        o->header.gfx.node.flags &= ~GRAPH_RENDER_INVISIBLE;
        if (k->anims) {
            anim = m->state >= M_HELD ? (m->kind == T_BARREL ? 1 : k->hurt) : m->state == M_CHASE ? (m->animTime ? k->shoot : k->walk) : m->state == M_AIM ? k->shoot : m->state == M_HURT ? k->hurt : m->state == M_DYING ? k->die : k->stand;
            if (anim != m->anim) {
                o->oAnimations = k->anims;
                geo_obj_init_animation(&o->header.gfx, (struct Animation **) k->anims + anim);
                m->anim = anim;
            }
        }
        if (m->animTime) m->animTime--;
        if (k->look & LOOK_CYCLE) o->oAnimState++; /* the switch in the model starts again at 0 */
        else o->oAnimState = k->state;
        if (m->kind == T_BARREL && m->time) o->oAnimState = 1;
        o->oOpacity = k->opacity;
        if (m->kind == T_FX_BOOM) o->oAnimState = min((18 - m->time) / 2, 8);
        if (m->kind == T_FX_SPARK) o->oAnimState = 12 - m->time;
        if (m->kind == T_FX_MIST) o->oOpacity = min(m->time * 24, 200);
        if (k->look & LOOK_HIDE) { /* a ghost: hard to see until it bites */
            o->oOpacity = m->state >= M_AIM || m->animTime ? 255 : 60;
            if (m->state <= M_CHASE && !m->animTime && turn % 3) o->header.gfx.node.flags |= k->geo == kinds[T_GHOST]->geo && kinds[T_CHARGER]->geo == k->geo ? GRAPH_RENDER_INVISIBLE : 0;
        }
        wide = m->scale * min(2 - m->squash, 1.5f);
        if (m->kind >= T_BOSS_KING && m->kind <= T_BOSS_BOWSER && m->state == M_DYING) wide = m->scale * m->squash;
        if (m->kind == T_FX_BOOM) wide = m->scale * (1.8f - m->time * 0.05f);
        if (m->kind == T_FX_MIST) wide = m->scale * (1.8f - m->time * 0.08f);
        z = m->body.z + k->lift * m->squash;
        if (k->look & LOOK_HOVER) z += 14 + sins(turn * 0x600 + i * 0x1000) * 10;
        o->header.gfx.angle[0] = (m->kind >= T_W_TRIPLE && m->kind < T_W_SHELL) || m->kind == T_W_STAR ? 0x3000 : m->pitch;
        place(o, m->body.x, m->body.y, z, k->look & LOOK_SPIN ? turn * (m->state == M_SHOT ? 0x1000 : 0x400) : m->yaw + 0x4000, wide, wide * k->tall * m->squash / min(2 - m->squash, 1.5f));
        if (m->state >= M_SHOT) o->header.gfx.scale[1] = wide;
        if (m->state == M_HELD) { /* small and near, so that he sees over it */
            f32 near = 0.55f, shrink = 0.2f * near, wild = (m->time < 40 ? sins(turn * 0x3000) * 3 : sins(turn * 0x1000)) * near; /* as near as the arms, so that no wall hides it */
            wide *= shrink;
            place(o, view.x + view.fx * 62 * near + view.fy * wild, view.y + view.fy * 62 * near - view.fx * wild, view.z - 40 * near + k->lift * shrink * m->squash, player.yaw - 0x4000 + (s16) (wild / near * 0x200), wide, wide * k->tall * m->squash / min(2 - m->squash, 1.5f));
        }
        if (m->state == M_THROWN) {
            f32 grow = min(1, 0.2f + m->age * 0.27f);
            o->header.gfx.angle[0] = m->age * 0x1400;
            place(o, m->body.x, m->body.y, m->body.z + k->lift * grow, m->yaw - 0x4000, wide * grow, wide * grow * k->tall);
        }
        if (m->top) {
            f32 x = m->body.x, y = m->body.y, tall = k->topLift * m->squash;
            m->top->header.gfx.node.flags &= ~GRAPH_RENDER_INVISIBLE;
            if (k->topLook & LOOK_CYCLE) m->top->oAnimState++;
            else m->top->oAnimState = 0;
            if (k->look & LOOK_IRIS) x += coss(m->yaw) * 92 * m->scale, y += sins(m->yaw) * 92 * m->scale;
            place(m->top, x, y, z - k->lift * m->squash + tall, k->topLook & LOOK_SPIN ? turn * 0x400 : m->yaw + 0x4000, k->topScale, k->topScale * m->squash);
        }
    }
    choose(drawn);
    dropped = 0; /* area_update_objects comes next */
}

/* the foe nearest to the middle of the picture; dx, dy, dz: from the eye to it */
struct Mob *aim_at(f32 *dx, f32 *dy, f32 *dz, f32 reach) {
    struct Mob *best = NULL;
    f32 least = 1e9f;
    s32 i;
    for (i = 0; i < nLive; i++) {
        struct Mob *m = live[i];
        f32 x = m->body.x - view.x, y = m->body.y - view.y, ahead = x * view.fx + y * view.fy, side = absf(x * view.fy - y * view.fx), off;
        struct Hit h;
        if (!IS_ALIVE(m) && m->kind != T_BARREL) continue;
        if (ahead < 0 || ahead > reach + m->body.radius) continue;
        off = side - m->body.radius * 1.2f;
        if (off > ahead * 0.1f) continue;
        off = max(off, 0) / (ahead + 50) * 9000 + ahead + (m->kind == T_BARREL ? 1500 : 0);
        if (off >= least) continue;
        if (ray(view.x, view.y, view.z, m->body.x, m->body.y, CHEST(m), &h) && ray(view.x, view.y, view.z, m->body.x, m->body.y, m->body.z + m->body.height, &h)) continue;
        least = off;
        best = m;
        *dx = x;
        *dy = y;
        *dz = CHEST(m) - view.z;
    }
    return best;
}
/* Round shadows under everything. The game's own ones ask for the slope of the floor again and again; ours is always level. Called by the fast copy of its drawing code. */
Gfx *fast_create_shadow_below_xyz(f32 x, f32 y, f32 z, s16 size, u8 solidity, s8 type) {
    extern Gfx dl_shadow_circle[], dl_shadow_4_verts[], dl_shadow_end[];
    struct Sector *s;
    f32 dx = x - view.x, dy = -z - view.y, up, half = size * 0.5f;
    Vtx *v;
    Gfx *g, *list;
    s32 i;
    if (dx * dx + dy * dy > 3200.0f * 3200.0f) return NULL;
    s = sector_at(x, -z);
    up = y - s->floor;
    if (up > 500 || up < -60 || view.z < s->floor) return NULL;
    v = alloc_display_list(4 * sizeof(Vtx) + 5 * sizeof(Gfx));
    if (!v) return NULL;
    g = list = (Gfx *) (v + 4);
    half *= 1 - up * 0.0012f;
    for (i = 0; i < 4; i++) {
        make_vertex(v, i, i & 1 ? half : -half, 2 - up, i & 2 ? half : -half, (i & 1 ? 15 : -15) * 32, (i & 2 ? 15 : -15) * 32, 255, 255, 255, solidity * (1 - up * 0.0014f));
    }
    gSPDisplayList(g++, dl_shadow_circle);
    gSPVertex(g++, v, 4, 0);
    gSPDisplayList(g++, dl_shadow_4_verts);
    gSPDisplayList(g++, dl_shadow_end);
    gSPEndDisplayList(g);
    return list;
}
