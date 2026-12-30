/* A game can go on another day: eight letters hold the world and what Mario brings into it. Nothing is saved on the cartridge, the start from power-on depends on what is there. */
#include "play.h"

const char passwordLetters[] = "ABCDEFGHJKLMNPQRSTUVWXY%23456789"; /* 5 bits each, without I, O, 0 and 1. The Z of this font looks like its 2 */

/* One number below 2^32, put together from these (each times the sizes of all behind it): world, difficulty, weapons (from the triple cannon on), coins in tens (from 21: the same
   with the big purse), shield in twenties, health in twenties (from 1), lives. And 8 bits to check them, which also veil the others.
   Before there were ten weapons these were bit fields. Such passwords still work: their check differs in its highest bit, so no password can be read both ways. */
static const u16 sizes[] = { 36, 3, 256, 62, 11, 10, 8 };
static u32 check(u32 v) { return (v ^ 0x800C0175) * 0x9E3779B1u >> 24; }
static u32 veil(u32 c) { return (c + 1) * 0x5DEECE6Du; }
static u32 part(s32 v, s32 size, s32 least, s32 most) { /* rounded */
    v = (v + size / 2) / size;
    return v < least ? least : v > most ? most : v;
}

void password_make(u8 *letters, struct Player *p, s32 number, s32 lives) {
    const char *name = LEVELS[number].name;
    s32 big = p->purse > 200, i;
    u32 v = 0, c, x[7];
    x[0] = (name[1] - '1') * 9 + name[3] - '1';
    x[1] = game.skill;
    x[2] = p->owned >> W_TRIPLE;
    x[3] = big * 21 + part(p->coins, 10, 0, big ? 40 : 20);
    x[4] = part(p->armor, 20, 0, 10);
    x[5] = part(p->health, 20, 1, 10) - 1;
    x[6] = part(lives, 1, 0, 7);
    for (i = 0; i < 7; i++) v = v * sizes[i] + x[i];
    c = check(v);
    v ^= veil(c);
    for (i = 0; i < 6; i++) letters[i] = v >> 5 * i & 31;
    letters[6] = v >> 30 | (c & 7) << 2;
    letters[7] = c >> 3;
}

s32 password_take(const u8 *letters) {
    u32 v = letters[6] << 30, c = letters[6] >> 2 | letters[7] << 3, x[7];
    s32 i, n;
    for (i = 0; i < 6; i++) v |= letters[i] << 5 * i;
    v ^= veil(c);
    if (check(v) == c) {
        for (i = 6; i >= 0; i--) x[i] = v % sizes[i], v /= sizes[i];
        if (v) return -1;
    } else if ((check(v) ^ 0x80) == c) { /* from before */
        x[0] = v & 63;
        x[1] = v >> 6 & 3;
        x[2] = v >> 8 & 63;
        x[3] = v >> 14 & 63;
        if (x[3] > (v >> 20 & 1 ? 40 : 20)) return -1;
        x[3] += (v >> 20 & 1) * 21;
        x[4] = v >> 21 & 15;
        x[5] = (v >> 25 & 15) - 1; /* 0 becomes too much */
        x[6] = v >> 29;
        for (i = 0; i < 7; i++) if (x[i] >= sizes[i]) return -1;
    } else return -1;
    n = find_level(x[0] / 9 + 1, x[0] % 9 + 1);
    if (n < 0) return -2 - x[0] / 9; /* right, but that episode is another input file */
    game.skill = x[1];
    game.lives = x[6];
    player.owned = 1 << W_FIST | 1 << W_CANNON | x[2] << W_TRIPLE;
    player.purse = x[3] > 20 ? 400 : 200;
    if (x[3] > 20) x[3] -= 21;
    player.armor = x[4] * 20;
    player.health = (x[5] + 1) * 20;
    player.coins = 400;
    player.before = x[3] ? 0 : weapon_best(); /* without coins he waits for them with the glove */
    player.coins = x[3] * 10;
    player.weapon = player.nextWeapon = weapon_best();
    return n;
}
