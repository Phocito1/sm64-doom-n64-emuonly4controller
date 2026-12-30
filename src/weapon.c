/* What Mario holds in front of the camera, and what comes out of it. Coins are the ammunition. */
#include "play.h"

static const struct { s16 cost, cool, damage, kick; } stats[WEAPONS] = {
    [W_FIST] = { 0, 12, 22, 0 }, [W_CANNON] = { 1, 8, 12, 6 }, [W_TRIPLE] = { 3, 24, 13, 12 }, [W_GATLING] = { 1, 3, 11, 4 }, [W_BOMBS] = { 5, 22, 110, 14 }, [W_FIRE] = { 1, 3, 20, 3 }, [W_STAR] = { 40, 40, 400, 16 }, [W_SHELL] = { 0, 3, 9, 2 }, [W_RED] = { 4, 24, 40, 0 }, [W_GRAB] = { 0, 12, 10, 0 },
};

s32 weapon_cost(u32 w) { return stats[w].cost; }

static s32 payable(s32 w) { return player.owned & 1 << w && player.coins >= stats[w].cost; }

void weapon_give(u32 w) {
    if (!(player.owned & 1 << w)) player.nextWeapon = w, player.before = player.wait = 0;
    player.owned |= 1 << w;
}

s32 weapon_best(void) {
    static const u8 order[] = { W_FIRE, W_GATLING, W_TRIPLE, W_CANNON, W_SHELL, W_FIST };
    s32 i = 0;
    while (!payable(order[i])) i++;
    return order[i];
}

void weapon_again(void) {
    s32 w = player.before, bare = player.nextWeapon == W_FIST || player.nextWeapon == W_SHELL, blast = w == W_BOMBS || w == W_STAR, held = gControllers[0].buttonDown & Z_TRIG;
    if (!w) return;
    /* not in the middle of a burst, and no bomb goes off that he did not ask for: that one waits for a second without a shot */
    if (player.coins >= min(5 * stats[w].cost, stats[w].cost + 10) && !(blast ? held || player.shotTime < 30 : held && !bare)) {
        player.nextWeapon = w;
        player.before = 0;
        player.wait = blast;
    } else if (bare && player.coins >= 5) {
        player.nextWeapon = weapon_best(); /* meanwhile something smaller */
    }
}

static void change(s32 by) {
    s32 w = player.nextWeapon, i, dear = FALSE;
    for (i = 0; i < WEAPONS; i++) {
        w = (w + by + WEAPONS) % WEAPONS;
        if (payable(w)) break;
        if (player.owned & 1 << w) dear = TRUE;
    }
    if (dear) sound_here(SOUND_MENU_CAMERA_BUZZ); /* one was left out for want of coins */
    if (w != player.nextWeapon) player.before = player.wait = 0;
    player.nextWeapon = w;
}

static void punch(f32 reach, s32 damage) {
    f32 dx, dy, dz;
    struct Mob *m = aim_at(&dx, &dy, &dz, reach);
    if (m && dx * dx + dy * dy < (reach + m->body.radius) * (reach + m->body.radius)) {
        mob_hurt(m, player.power[POWER_WING] ? damage * 4 : damage, NULL, player.body.x, player.body.y);
        sound_at(SOUND_ACTION_HIT, m->body.x, m->body.y, m->body.z + 80);
        puff(m->body.x - view.fx * m->body.radius, m->body.y - view.fy * m->body.radius, player.body.z + 100, 1);
        player.shake = 6;
    }
}

static void launch(u32 kind, f32 angle, f32 lift, s32 damage) {
    f32 dx, dy, dz, d, speed = kinds[kind]->speed, fx = view.fx, fy = view.fy, up = 0, c = coss((s32) angle), s = sins((s32) angle), z = view.z - 22, x, y;
    struct Hit h;
    if (aim_at(&dx, &dy, &dz, 9000)) { /* like in the old days, up and down is aimed for you */
        d = sqrtf(dx * dx + dy * dy) + 1;
        fx = dx / d;
        fy = dy / d;
        up = (dz + 22) / d;
        if (up > 1.2f) up = 1.2f;
        if (up < -1.2f) up = -1.2f;
    }
    if (kind == T_SHOT_SHELL) up = 0, z = player.body.z + 45; /* kicked: it stays on the floor */
    x = fx * c - fy * s;
    y = fx * s + fy * c;
    d = 40;
    if (ray(view.x, view.y, z, view.x + x * d, view.y + y * d, z, &h)) d = 0; /* with the nose at the wall */
    shoot(kind, NULL, view.x + x * d + view.fy * 8, view.y + y * d - view.fx * 8, z, x * speed, y * speed, up * speed + lift, damage);
}

/* three red shells at most: the oldest one goes when a fourth is kicked */
static void kick(s32 damage) {
    static u32 voice;
    struct Mob *old = NULL;
    s32 i, n = 0;
    for (i = 0; i < mobsUsed; i++) {
        struct Mob *m = &mobs[i];
        if (m->state != M_SHOT || m->kind != T_SHOT_SHELL) continue;
        n++;
        if (!old || m->age > old->age) old = m;
    }
    if (n >= 3) old->time = 1;
    launch(T_SHOT_SHELL, 0, 0, damage);
    sound_here(SOUND_ACTION_THROW);
    if (voice++ % 3 == 0) sound_here(SOUND_MARIO_PUNCH_HOO); /* the game's own kick */
}

static void fire(void) {
    static u32 voice;
    s32 w = player.weapon, i, damage = stats[w].damage;
    f32 wild = (random_u16() / 65536.0f - 0.5f);
    player.coins -= stats[w].cost;
    player.cool = stats[w].cool;
    player.shotTime = 0;
    if (w != W_FIST && w < W_SHELL) view.light = 40;
    switch (w) {
        case W_FIST:
            voice++;
            sound_here(voice % 3 == 0 ? SOUND_MARIO_PUNCH_HOO : voice % 3 == 1 ? SOUND_MARIO_PUNCH_YAH : SOUND_MARIO_PUNCH_WAH);
            punch(150, damage);
            return;
        case W_CANNON: launch(T_SHOT_COIN, wild * 200, 0, damage); sound_here(SOUND_GENERAL_COIN_SPURT); break;
        case W_TRIPLE:
            for (i = -3; i <= 3; i++) launch(T_SHOT_COIN, i * 330 + wild * 150, (i & 1) * 5, damage);
            sound_here(SOUND_GENERAL_RACE_GUN_SHOT);
            break;
        case W_GATLING: launch(T_SHOT_COIN, wild * 700, wild * 4, damage); sound_here(SOUND_GENERAL_COIN_SPURT); break;
        case W_BOMBS: launch(T_SHOT_BOMB, 0, 12, damage); sound_here(SOUND_OBJ_CANNON4); break;
        case W_FIRE: launch(T_SHOT_FLAME, wild * 300, 0, damage); if (game.time & 1) sound_here(SOUND_OBJ_FLAME_BLOWN); break;
        case W_STAR: launch(T_SHOT_STAR, 0, 0, damage); sound_here(SOUND_OBJ_POUNDING_CANNON); break;
        case W_SHELL: punch(170, damage); break;
        case W_RED: kick(damage); break;
    }
    player.shake = max(player.shake, stats[w].kick * 0.4f);
    noise();
}

void weapon_update(void) {
    struct Controller *c = &gControllers[0];
    s32 w = player.weapon, want = c->buttonDown & Z_TRIG;
    if (view.light > 0) view.light = max(view.light - 14, 0);
    if (player.shotTime < 1000) player.shotTime++;
    if (player.cool > 0) player.cool--;
    weapon_again();
    if (c->buttonPressed & U_CBUTTONS) change(1);
    if (c->buttonPressed & D_CBUTTONS) change(-1);
    if (player.nextWeapon != w) { /* down with the old one, up with the new one */
        if (++player.swap >= 6) {
            player.weapon = player.nextWeapon;
            sound_here(SOUND_ACTION_SIDE_FLIP_UNK);
        }
        return;
    }
    if (player.swap > 0) {
        player.swap--;
        return;
    }
    player.spin *= 0.92f;
    if (w == W_SHELL && want) {
        player.spin = 0x2000;
        play_sound(SOUND_MOVING_SLIDE_DOWN_POLE, gGlobalSoundSource);
    }
    if (w == W_GATLING && want) player.spin = 0xE38;
    if (!want) player.wait = FALSE;
    if (w == W_GRAB) {
        static u32 asked, press; /* a press that came a little too early counts as soon as it can. Who holds Z lifts the next small foe that comes near, but no Bob-omb, and only one */
        if (c->buttonPressed & Z_TRIG) asked = gGlobalTimer, press = TRUE;
        else if (want && !player.held && !player.wait && player.shotTime > stats[w].cool + 3) asked = gGlobalTimer, press = FALSE;
        if (asked && gGlobalTimer - asked < 10 && !player.cool) {
            s32 n = grab(press);
            asked = 0;
            player.shotTime = 0;
            player.cool = stats[w].cool;
            if (n > 0) {
                player.cool = 8;
                player.wait = TRUE;
                return;
            }
            if (n < 0) message("Too heavy!"), sound_here(SOUND_MARIO_UH2);
            else sound_here(SOUND_ACTION_CLAP_HANDS_COLD);
            if (press) punch(150, stats[w].damage);
        }
        return;
    }
    if (!want || player.cool || player.wait) return;
    if (player.coins < stats[w].cost) { /* the purse is empty: the best that still works, until there are coins again */
        sound_here(SOUND_MENU_CAMERA_BUZZ);
        message("Not enough coins");
        player.cool = 10;
        player.nextWeapon = weapon_best();
        if (!player.before) player.before = w; /* else this one was only the stand-in */
        return;
    }
    if ((w == W_FIST || w == W_BOMBS || w == W_STAR) && !(c->buttonPressed & Z_TRIG) && player.shotTime < stats[w].cool + 3) return;
    fire();
}

/* ---- drawing: called three times, for solid parts, parts with holes and see-through parts ---- */

Gfx *weapon_draw(u32 layer) {
    static u32 turn;
    s32 i, w = player.weapon, n = weaponFirst[w + 1] - weaponFirst[w], kick;
    Gfx *list, *g;
    Mtx *m;
    f32 down, side, back;
    if (game.state != G_PLAY || player.dead) return NULL;
    if (layer == LAYER_OPAQUE) turn = (turn + (u32) player.spin) & 0xFFFF;
    list = g = alloc_display_list((n * 3 + 1) * sizeof(Gfx));
    if (!list) return NULL;
    kick = max(0, 6 - player.shotTime) * stats[w].kick / 6;
    down = player.swap * 7.0f + absf(player.sway) * 0.35f;
    side = player.sway * 0.6f;
    back = kick;
    for (i = weaponFirst[w]; i < weaponFirst[w + 1]; i++) {
        const struct Part *p = &weaponParts[i];
        Mat4 a, b;
        Vec3f at;
        Vec3s r;
        f32 scale = p->scale;
        s32 k = i - weaponFirst[w];
        if ((u32) p->layer != layer) continue;
        at[0] = p->at[0] + side;
        at[1] = p->at[1] - down;
        at[2] = p->at[2] + back;
        r[0] = p->turn[0] * 182;
        r[1] = p->turn[1] * 182;
        r[2] = p->turn[2] * 182;
        if (w == W_FIST && player.shotTime < 8) {
            f32 out = sins(player.shotTime * 0x1000);
            at[2] -= out * 26;
            at[0] -= out * 9;
            at[1] += out * 7;
        }
        if (w == W_CANNON && p->layer == LAYER_ALPHA && player.shotTime < 4) continue;
        if (w == W_TRIPLE && p->layer == LAYER_ALPHA && player.shotTime < 14) continue;
        if (w == W_BOMBS && k > 0 && player.shotTime < 16) at[1] -= (16 - player.shotTime) * 2;
        if (w == W_GATLING && k > 0) {
            s16 where = (k - 1) * 0x2AAB + turn;
            at[0] = 14 + side + 7.5f * sins(where);
            at[1] = -21 - down + 7.5f * coss(where);
        }
        if (w == W_FIRE && k > 0) scale *= 0.85f + (gGlobalTimer & 3) * 0.1f + (player.shotTime < 4 ? 0.5f : 0);
        if (w == W_STAR && k > 0) r[1] += turn = gGlobalTimer * 0x400;
        if (w == W_RED && k == 3) {
            if (player.shotTime < 10) continue;
            if (player.shotTime < 22) at[1] -= (22 - player.shotTime) * 2; /* the next one comes up */
            r[1] += (gGlobalTimer * 0x180) & 0xFFFF;
        }
        if (w == W_RED && player.shotTime < 8) at[2] -= sins(player.shotTime * 0x1000) * 9, at[1] -= sins(player.shotTime * 0x1000) * 2; /* not farther: the end of the sleeve would be seen */
        if (w == W_GRAB) {
            f32 out = player.shotTime < 8 ? sins(player.shotTime * 0x1000) : 0;
            at[2] -= out * 10; /* not farther: the ends of the sleeves would be seen */
            at[1] -= out * 1;
            if (player.held) at[1] += 1, at[0] += k < 3 ? -2 : 2; /* a little apart, round what he carries */
        }
        if (w == W_SHELL && k == 3) r[1] += turn, at[2] -= player.spin > 0x1000 ? 10 : 0;
        /* everything smaller and nearer: looks the same, but never sticks in a wall */
        at[0] *= 0.55f, at[1] *= 0.55f, at[2] *= 0.55f, scale *= 0.55f;
        mtxf_rotate_zxy_and_translate(a, at, r);
        vec3f_set(at, scale, scale, scale);
        mtxf_scale_vec3f(b, a, at);
        m = alloc_display_list(sizeof(Mtx));
        if (!m) return NULL;
        mtxf_to_mtx(m, b);
        gSPMatrix(g++, VIRTUAL_TO_PHYSICAL(m), G_MTX_MODELVIEW | G_MTX_MUL | G_MTX_PUSH);
        gSPDisplayList(g++, p->list);
        gSPPopMatrix(g++, G_MTX_MODELVIEW);
    }
    gSPEndDisplayList(g++);
    return list;
}
