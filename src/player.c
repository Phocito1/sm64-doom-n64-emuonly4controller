/* The player: Mario in first person. */
#include "play.h"

struct Player player, playerEntry;
static f32 lastX, lastY; /* where the lines were looked at last: somebody may push him in between */

static void nothing_but(struct Player *p, s32 health, s32 coins) {
    bzero(p, sizeof(*p));
    p->health = health;
    p->coins = coins;
    p->purse = 200;
    p->owned = 1 << W_FIST | 1 << W_CANNON;
    p->weapon = p->nextWeapon = W_CANNON;
}

/* What he would have found on the way here: for who begins with a later world on the title or comes to a new episode, and for who comes back after losing a life. Never less than he has */
static void kit(struct Player *p, s32 number) {
    const char *name = LEVELS[number].name;
    s32 m = name[3] - '0' + (name[1] == '4'), w = 0, n = 0, shield = 0; /* the fourth episode begins harder */
    if (m >= 2) w = 1 << W_TRIPLE, n = 100;
    if (m >= 3) w |= 1 << W_GATLING | 1 << W_BOMBS, n = 150, shield = 50;
    if (m >= 5) n = 200, shield = 100;
    if (w & ~p->owned && p->nextWeapon <= W_CANNON) {
        p->weapon = p->nextWeapon = m >= 3 ? W_GATLING : W_TRIPLE;
        if (p->before < W_GATLING) p->before = 0; /* a better one that ran out comes back */
    }
    p->owned |= w;
    p->coins = max(p->coins, n);
    p->armor = max(p->armor, shield);
}

void player_new_game(void) {
    nothing_but(&player, FULL, 50);
}

void player_fresh(struct Player *p, s32 number) {
    nothing_but(p, FULL, 50);
    kit(p, number);
}

/* a new level: keeps weapons, coins, health and shield; keys and power-ups stay behind. The same level again, for a life: with what he brought into it, but healthy, and with the kit at least */
void player_start(void) {
    s32 i, again = game.keep == KEEP_RETRY;
    struct Player old = again ? playerEntry : player;
    nothing_but(&player, FULL, 50);
    if (game.keep) {
        player.health = max(old.health, again ? FULL : 1);
        player.armor = old.armor;
        player.coins = max(old.coins, again ? 50 : 0);
        player.purse = old.purse;
        player.owned = old.owned;
        player.weapon = player.nextWeapon = old.nextWeapon;
        player.before = old.before;
        player.wait = old.wait;
    }
    if (!game.keep || again) kit(&player, game.number);
    player.shotTime = 100;
    weapon_again();
    player.weapon = player.nextWeapon;
    playerEntry = player;
    player.body.radius = PLAYER_RADIUS;
    player.body.height = PLAYER_HEIGHT;
    player.body.step = STEP;
    player.body.player = TRUE;
    for (i = 0; i < level.nSpawns; i++) {
        struct Spawn *s = &level.spawns[i];
        if (s->kind == T_START) {
            player.body.x = s->x;
            player.body.y = s->y;
            player.yaw = s->angle * 0x2000;
        }
    }
    player.body.z = sector_at(player.body.x, player.body.y)->floor;
    body_place(&player.body);
    player.body.z = player.body.floor;
    player.body.ground = TRUE;
    lastX = player.body.x;
    lastY = player.body.y;
    player.eye = PLAYER_EYE;
}

void player_hurt(s32 damage, f32 x, f32 y) {
    f32 dx = player.body.x - x, dy = player.body.y - y, d = sqrtf(dx * dx + dy * dy) + 1;
    if (player.dead || damage <= 0 || game.exit || player.power[POWER_STAR]) return;
    if (game.skill == 0) damage = (damage + 1) / 2;
    if (player.armor > 0) {
        s32 less = min(player.armor, damage / (player.armor > 100 ? 2 : 3));
        player.armor -= less;
        damage -= less;
    }
    player.health -= damage;
    player.hurt = min(player.hurt + damage, 24);
    player.shake = min(4 + damage * 0.5f, 20);
    if (d > 2) {
        player.hurtFrom = atan2s(-dx, -dy);
        player.hurtTime = 30;
        player.body.vx += dx / d * min(damage, 25);
        player.body.vy += dy / d * min(damage, 25);
    }
    if (player.health <= 0 && player.body.sector->special == 11) { /* the first world is won, nobody takes that away any more */
        player.health = 1;
        level_exit(FALSE);
        return;
    }
    if (player.health <= 0) {
        player.health = 0;
        player.dead = 1;
        sound_here(SOUND_MARIO_DYING);
        return;
    }
    if (game.time % 8 < 4 || damage > 12) sound_here(damage > 12 ? SOUND_MARIO_ATTACKED : SOUND_MARIO_OOOF2);
}

static f32 stick(s32 v) { /* -1..1, a little finer around the middle */
    f32 a = absf((f32) v), s;
    if (a < 8) return 0;
    s = (a - 8) / 60.0f;
    if (s > 1) s = 1;
    s = s * (0.45f + 0.55f * s);
    return v < 0 ? -s : s;
}

/* The same for turning, but above 104 it goes on, up to three times as fast. No stick of the console gets there: it is for the mouse of the play window */
static f32 turning(s32 v) {
    f32 a = absf((f32) v);
    if (a <= 104) return stick(v);
    a = 1 + (a - 104) * 2 / 23;
    return v < 0 ? -a : a;
}

static void floor_effects(void) {
    struct Sector *s = player.body.sector;
    s32 hurt = 0, i;
    if (s->special == 9) { /* a secret */
        s->special = 0;
        game.secretsDone++;
        player.health = max(player.health, min(player.health + 10, 200));
        player.coins = max(player.coins, min(player.coins + 20, player.purse));
        message("A SECRET! Health and coins for you");
        play_puzzle_jingle();
    }
    if (s->special == 11 && !game.exit) { /* the floor that ends the first world: 5 seconds in this room, on the ground or not, whatever he has or picks up. It hurts, but it does not kill */
        if (messageTime <= 0) message("Stay here, this is the way out");
        if (++player.ending % 30 == 0) {
            player.health = max(player.health - 20, 1);
            player.hurt = 12;
            sound_here(SOUND_MARIO_ON_FIRE);
            if (player.ending >= 150) level_exit(FALSE);
        }
    }
    switch (s->special) {
        case 5: hurt = 6; break;
        case 7: hurt = 3; break;
        case 4: case 16: case PIT_HOT: hurt = 12; break;
    }
    if (!hurt || player.power[POWER_METAL] || player.body.z > s->floor + 200 || (player.body.ground && player.body.z > s->floor + 1)) { /* a hop is no way out: it burns on in the air, and only cools down slowly beside it */
        if (player.burn && game.time & 1) player.burn--;
        return;
    }
    if (++player.burn >= 30) {
        player.burn = 0;
        player_hurt(hurt, player.body.x, player.body.y);
        for (i = 0; i < 2; i++) puff(player.body.x + view.fx * 60, player.body.y + view.fy * 60, player.body.z, 1.5f);
        if (!player.dead) sound_here(SOUND_MARIO_ON_FIRE);
    }
}

void player_update(void) {
    struct Body *b = &player.body;
    struct Controller *c = &gControllers[0];
    u32 down = c->buttonDown;
    f32 ahead, turn, side = 0, fx, fy, speed, grip, oldZ = b->z;
    s32 i;

    if (player.hurt) player.hurt--;
    if (player.flash) player.flash--;
    if (player.hurtTime) player.hurtTime--;
    if (player.rivalTime) player.rivalTime--;
    player.shake *= 0.8f;
    for (i = 0; i < POWERS; i++) if (player.power[i]) player.power[i]--;
    if (player.dead) {
        if (player.dead < 1000) player.dead++;
        player.eye = max(player.eye - 5, 24);
        b->vx *= 0.85f;
        b->vy *= 0.85f;
        body_move(b, b->vx, b->vy);
        b->z = max(b->floor, b->z - 20);
        player.bob = player.sway = 0;
        return;
    }
    ahead = stick(c->rawStickY);
    turn = turning(c->rawStickX);
    if (down & R_CBUTTONS) side += 1;
    if (down & L_CBUTTONS) side -= 1;
    if (down & R_TRIG) side += turn, turn = 0;
    side = side > 1 ? 1 : side < -1 ? -1 : side;
    player.yaw -= turn * 0x4C0;
    fx = coss(player.yaw);
    fy = sins(player.yaw);
    speed = player.power[POWER_WING] ? 52 : 44;
    if (player.held) speed *= 0.85f;
    grip = b->ground ? 0.22f : 0.07f;
    b->vx += ((fx * ahead + fy * side * 0.9f) * speed - b->vx) * grip;
    b->vy += ((fy * ahead - fx * side * 0.9f) * speed - b->vy) * grip;
    if (c->buttonPressed & A_BUTTON && b->ground) {
        b->vz = (b->sector->special == PIT || b->sector->special == PIT_HOT) && b->z < b->sector->floor + 1 ? 58 : player.power[POWER_WING] ? 46 : 34; /* 58: out of a pit that has no other way out */
        b->ground = FALSE;
        sound_here(SOUND_MARIO_YAH_WAH_HOO + ((random_u16() % 3) << 16));
    }

    body_move(b, b->vx, b->vy);
    if (b->ground && b->floor < b->z - STEP) b->ground = FALSE, b->vz = 0;
    if (b->ground) {
        b->z = b->floor;
    } else {
        b->vz -= 4;
        if (player.power[POWER_WING] && down & A_BUTTON && b->vz < -8) b->vz = -8; /* glides */
        if (b->vz < -75) b->vz = -75;
        b->z += b->vz;
        if (b->z + b->height > b->ceil) b->z = b->ceil - b->height, b->vz = min(b->vz, 0);
        if (b->z <= b->floor) {
            b->z = b->floor;
            b->ground = TRUE;
            if (b->vz < -40) player.eye -= 30, sound_here(SOUND_MARIO_UH2);
            sound_here(SOUND_ACTION_TERRAIN_LANDING);
            b->vz = 0;
        }
    }
    if (b->ground) player.eye -= b->z - oldZ; /* the eye follows steps smoothly */
    player.eye = max(player.eye, 50);
    player.eye = min(player.eye, 260);
    player.eye += (PLAYER_EYE - player.eye) * 0.3f;
    speed = sqrtf(b->vx * b->vx + b->vy * b->vy);
    player.bobPhase += 0x1300;
    player.bob += ((b->ground ? sins(player.bobPhase) * speed * 0.13f : 0) - player.bob) * 0.5f;
    player.sway += ((b->ground ? coss((player.bobPhase - 0x2000) / 2) * speed * 0.16f : 0) - player.sway) * 0.4f;
    if (b->ground && speed > 15 && (player.stepTime += speed) > 420) {
        player.stepTime = 0;
        sound_here(player.power[POWER_METAL] ? SOUND_ACTION_METAL_STEP : SOUND_ACTION_TERRAIN_STEP + (SOUND_TERRAIN_STONE << 16));
    }

    if (absf(b->x - lastX) + absf(b->y - lastY) < 600) cross_lines(b, lastX, lastY, NULL);
    lastX = b->x;
    lastY = b->y;
    if (c->buttonPressed & B_BUTTON) use_line(b->x, b->y, fx, fy, NULL);
    floor_effects();
}

void view_update(void) {
    struct Body *b = &player.body;
    s16 yaw = player.yaw;
    f32 z = b->z + player.eye + player.bob;
    if (player.shake > 0.5f) {
        yaw += sins(gGlobalTimer * 0x5000) * player.shake * 30;
        z += coss(gGlobalTimer * 0x7000) * player.shake;
    }
    view.x = b->x;
    view.y = b->y;
    view.z = min(z, b->ceil - 14);
    view.z = max(view.z, b->floor + 14);
    view.fx = coss(yaw);
    view.fy = sins(yaw);
    view.bright = player.power[POWER_LIGHT] > 90 || player.power[POWER_LIGHT] & 8;
}
