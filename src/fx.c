/* Sounds in the level, and everything flat that is drawn over the picture: counters, messages, menus. Uses the game's own fonts, meter and boxes. */
#include "play.h"
#include "stream.h"

const char *messageText;
s32 messageTime;

#define METER ((s16 *) 0x803325F2) /* x and y of the game's meter, sPowerMeterHUD in game/hud.c */
void render_dl_power_meter(s16 wedges);
void create_dl_scale_matrix(s8 push, f32 x, f32 y, f32 z);
extern Gfx dl_draw_text_bg_box[], dl_ia_text_begin[], dl_ia_text_end[];

/* The sound engine keeps looking at the place of a sound, seen from the camera: x right, y up, z towards the viewer. */
void sound_at(s32 sound, f32 x, f32 y, f32 z) {
    static f32 places[32][3];
    static u32 next;
    f32 *p = places[next++ & 31], dx = x - view.x, dy = y - view.y;
    if (absf(dx) + absf(dy) > 9000) return;
    p[0] = dx * view.fy - dy * view.fx;
    p[1] = z - view.z;
    p[2] = -(dx * view.fx + dy * view.fy);
    play_sound(sound, p);
}

void sound_here(s32 sound) { play_sound(sound, gGlobalSoundSource); }

void message(const char *text) {
    messageText = text;
    messageTime = 75;
}

/* ---- text ---- */

static u8 *dialog_text(const char *s) {
    static u8 out[64];
    s32 i;
    for (i = 0; s[i] && i < 62; i++) {
        char c = s[i];
        out[i] = c >= '0' && c <= '9' ? c - '0' : c >= 'A' && c <= 'Z' ? c - 'A' + 0x0A : c >= 'a' && c <= 'z' ? c - 'a' + 0x24 : c == '\'' ? 0x3E : c == '.' ? 0x3F : c == ',' ? 0x6F : c == '-' ? 0x9F :
                 c == '!' ? 0xF2 : c == '?' ? 0xF4 : c == ':' ? 0xE6 : c == '%' ? 0xF3 : c == '<' ? 0x52 : c == '>' ? 0x53 : c == '&' ? 0xE5 : c == '$' ? 0xF9 /* a coin */ : 0x9E;
    }
    out[i] = 0xFF;
    return out;
}

enum { LEFT, CENTER, RIGHT }; /* where x is */
static void text(s32 x, s32 y, const char *s, u32 rgb, s32 alpha, s32 where) {
    u8 *d = dialog_text(s);
    s32 left = get_str_x_pos_from_center(x, d, 0);
    if (where) x = where == RIGHT ? 2 * left - x : left;
    gSPDisplayList(gDisplayListHead++, dl_ia_text_begin);
    gDPSetEnvColor(gDisplayListHead++, 0, 0, 0, alpha);
    print_generic_string(x + 1, y - 1, d);
    gDPSetEnvColor(gDisplayListHead++, rgb >> 16, rgb >> 8 & 255, rgb & 255, alpha);
    print_generic_string(x, y, d);
    gSPDisplayList(gDisplayListHead++, dl_ia_text_end);
}

/* a box, x and y of its upper left corner, counted from the lower left of the screen. The game's box is 130 by 80. */
static void box(f32 x, f32 y, f32 w, f32 h, u32 rgb, s32 alpha) {
    create_dl_translation_matrix(MENU_MTX_PUSH, x, y, 0);
    create_dl_scale_matrix(MENU_MTX_NOPUSH, w / 130, h / 80, 1);
    gDPSetEnvColor(gDisplayListHead++, rgb >> 16, rgb >> 8 & 255, rgb & 255, alpha);
    gSPDisplayList(gDisplayListHead++, dl_draw_text_bg_box);
    gSPPopMatrix(gDisplayListHead++, G_MTX_MODELVIEW);
}

static const char *number(s32 n) {
    static char out[4][12];
    static s32 which;
    char *p = out[which++ & 3] + 11;
    *p = 0;
    do *--p = '0' + n % 10; while (n /= 10);
    return p;
}

static void key_icon(s32 x, s32 y, u32 rgb) {
    box(x - 1, y + 1, 9, 9, 0, 160);
    box(x, y, 7, 7, rgb, 255);
    box(x + 2, y - 2, 3, 3, 0, 255);
    box(x + 7, y - 2, 10, 3, rgb, 255);
    box(x + 11, y - 5, 2, 3, rgb, 255);
    box(x + 15, y - 5, 2, 4, rgb, 255);
}

static const char *const weaponNames[WEAPONS] = { "FIST", "COIN CANNON", "TRIPLE CANNON", "COIN GATLING", "BOB-OMB CANNON", "FIRE CANNON", "POWER STAR", "KOOPA SHELL", "RED SHELL", "THROWING GLOVES" };

static const char *world(s32 number);

/* two texts and a number between or behind them */
static const char *join(const char *a, s32 n, const char *b) {
    static char s[40];
    char *p = s;
    const char *q;
    for (; *a; a++) *p++ = *a;
    for (q = number(n); *q; q++) *p++ = *q;
    for (; *b; b++) *p++ = *b;
    *p = 0;
    return s;
}

/* the weapon in his hand and what a shot costs, red when he cannot pay it */
static void weapon_line(void) {
    s32 w = player.nextWeapon, cost = weapon_cost(w);
    char s[24];
    s32 n = 0;
    const char *p;
    for (p = weaponNames[w]; *p; p++) s[n++] = *p;
    if (cost) s[n++] = ' ', s[n++] = '$';
    s[n] = 0;
    text(302, 194, cost ? join(s, cost, "") : s, player.coins < cost ? 0xFF5040 : 0xFFE060, player.swap || messageTime > 60 ? 255 : 170, RIGHT);
}

/* the health of the last big foe that he hit */
static void rival_bar(void) {
    struct Mob *m = player.rival;
    s32 w;
    if (!player.rivalTime || !m || m->state < M_SLEEP || m->state > M_HURT) return;
    w = max(1, m->health * 80 / m->k->health);
    box(119, 224, 82, 8, 0, 200);
    box(120, 223, w, 6, w > 40 ? 0x60E040 : w > 20 ? 0xFFD020 : 0xFF3020, 255);
}

static void hud(void) {
    s32 wedges = (player.health * 8 + FULL - 1) / FULL, i, x, y = 44;
    if (wedges > 8) wedges = 8;
    METER[0] = 46;
    METER[1] = 196;
    render_dl_power_meter(player.dead ? 0 : wedges);
    print_text(232, 209, "+");
    print_text(248, 209, "*");
    print_text_fmt_int(262, 209, "%d", player.coins);
    text(46, 164, number(player.dead ? 0 : player.health), player.health > 25 ? 0xFFFFFF : 0xFF5040, 255, TRUE);
    if (player.armor) print_text(76, 209, ","), text(94, 210, number(player.armor), 0x80FF80, 255, FALSE);
    text(46, 150, join("Lives ", game.lives, ""), 0xC0C0C0, 200, CENTER);
    weapon_line();
    rival_bar();
    if (player.hurtTime && !player.dead) { /* where the last hit came from: a bar at that edge of the picture */
        s16 r = player.hurtFrom - player.yaw;
        s32 a = min(player.hurtTime * 12, 230);
        s32 side = r <= -0x2000 || r >= 0x2000, back = r >= 0x6000 || r <= -0x6000;
        s32 left = !side || back ? 120 : r > 0 ? 8 : 304, top = back ? 18 : side ? 160 : 232, w = !side || back ? 80 : 8, h = !side || back ? 8 : 80;
        box(left - 1, top + 1, w + 2, h + 2, 0, a);
        box(left, top, w, h, 0xFFB020, a); /* not red: the whole picture is red after a hard hit */
    }
    x = 24;
    if (player.keys & 1) key_icon(x, 34, 0x3060FF), x += 24;
    if (player.keys & 2) key_icon(x, 34, 0xFF2020), x += 24;
    if (player.keys & 4) key_icon(x, 34, 0xFFD020), x += 24;
    for (i = 0; i < POWERS; i++) {
        static const u32 colors[POWERS] = { 0xFFE060, 0x6080FF, 0xFF6060, 0xC0C0D0, 0xFFFFA0 };
        static const char *const names[POWERS] = { "Star", "Vanish", "Wing", "Metal", "Light" };
        if (player.power[i] <= 0) continue;
        text(24, y, names[i], colors[i], player.power[i] > 90 || player.power[i] & 8 ? 255 : 90, FALSE);
        text(62, y, number((player.power[i] + 29) / 30), colors[i], 255, FALSE);
        y += 14;
    }
    if (!player.dead && player.weapon != W_FIST) { /* where the shots go */
        box(159, 122, 2, 2, 0xFFFFFF, 200);
        box(153, 121, 3, 1, 0xFFFFFF, 120);
        box(164, 121, 3, 1, 0xFFFFFF, 120);
    }
}

static const char *world(s32 number) {
    static char s[] = "WORLD 1-1";
    s[6] = LEVELS[number].name[1];
    s[8] = LEVELS[number].name[3];
    return s;
}

static void row(s32 y, const char *name, s32 a, s32 b, s32 t) {
    char s[24];
    s32 n = 0;
    const char *p;
    if (game.stateTime < (u32) t || !b) return;
    text(84, y, name, 0xFFFFFF, 255, FALSE);
    for (p = number(a); *p; p++) s[n++] = *p;
    if (b >= 0) {
        s[n++] = ' ', s[n++] = 'o', s[n++] = 'f', s[n++] = ' ';
        for (p = number(b); *p; p++) s[n++] = *p;
    }
    s[n] = 0;
    text(190, y, s, a >= b && b > 0 ? 0xFFE060 : 0xFFFFFF, 255, FALSE);
}

static void choice(s32 y, const char *s, s32 on) {
    text(160, y, s, on ? 0xFFE060 : 0xC0C0C0, 255, TRUE);
}

/* the letters of a password round x, one of them can be chosen */
static void password(s32 x, s32 y, const u8 *letters, s32 chosen) {
    s32 i;
    for (i = 0; i < PASSWORD; i++) {
        char s[2] = { passwordLetters[letters[i]], 0 };
        s32 at = x - 53 + 14 * i + i / 4 * 8;
        if (i + 1 == chosen) box(at - 6, y - 1, 12, 2, 0xFFE060, 255);
        text(at, y, s, i + 1 == chosen ? 0xFFE060 : 0xFFFFFF, 255, CENTER);
    }
}

static void help(void) {
    text(160, 52, "Coins are your shots, and they heal you", 0xFFE060, 255, TRUE);
    text(160, 36, "Stick: walk   Z: shoot   A: jump   B: open   L: map", 0xC0C0C0, 255, TRUE);
    text(160, 20, "C left, right or hold R: sidestep   C up, down: weapon", 0xC0C0C0, 255, TRUE);
}

static void lives(s32 y) { /* the head and the number, like the game counts them */
    print_text(140, y, ",");
    print_text(156, y, "*");
    print_text_fmt_int(172, y, "%d", game.lives);
}

extern u32 renderStart, renderTime;

u8 passwordShown[PASSWORD]; /* the last one on the screen */

void overlay(void) {
    u8 *letters = passwordShown;
    renderTime = osGetCount() - renderStart;
    create_dl_ortho_matrix();
    if (game.state == G_PLAY) {
        if (player.power[POWER_VANISH]) box(0, 240, 320, 240, 0x4060FF, 30);
        if (player.power[POWER_METAL] > 90 || player.power[POWER_METAL] & 8) box(0, 240, 320, 240, 0xC0E0FF, 40);
        if (player.power[POWER_STAR] > 90 || player.power[POWER_STAR] & 8) box(0, 240, 320, 240, gGlobalTimer & 4 ? 0xFFFF80 : 0xFF80FF, 36);
        if (player.hurt) box(0, 240, 320, 240, 0xFF0000, min(player.hurt * 9, 75)); /* not more: he has to see what shoots at him */
        if (player.flash) box(0, 240, 320, 240, 0xFFF0A0, player.flash * 12);
        if (player.map & 2) {
            box(0, 240, 320, 240, 0, 150);
            create_dl_scale_matrix(MENU_MTX_PUSH, 1 / 16.0f, 1 / 16.0f, 1);
            gSPDisplayList(gDisplayListHead++, draw_map(player.map & 1));
            gSPPopMatrix(gDisplayListHead++, G_MTX_MODELVIEW);
            text(160, 16, world(game.number), 0xFFFFFF, 255, TRUE);
        }
        hud();
        if (messageTime > 0 && !game.paused) {
            s32 a = min(messageTime * 12, 255), left = get_str_x_pos_from_center(160, dialog_text(messageText), 0);
            box(left - 5, 76, 330 - 2 * left, 18, 0, a / 2);
            text(160, 60, messageText, 0xFFFFFF, a, TRUE);
            messageTime--;
        }
        if (game.time < 75 && !game.paused) print_text_centered(160, 150, world(game.number));
        if (player.dead > 40) {
            box(0, 240, 320, 240, 0x600000, min((player.dead - 40) * 3, 120));
            print_text_centered(160, 120, game.lives ? "MAMA MIA" : "GAME ENDS");
            if (game.lives) lives(96);
            if (player.dead > 70 && game.time & 16) text(160, 76, "Press A", 0xFFFFFF, 255, TRUE);
        }
        if (game.paused) {
            box(0, 240, 320, 240, 0, 130);
            print_text_centered(160, 184, "PAUSE");
            choice(160, "Go on", game.menu == 0);
            if (game.lives) choice(144, "Start again, for one life", game.menu == 1);
            else text(160, 144, "Start again: no life left", game.menu == 1 ? 0x907040 : 0x707070, 255, CENTER);
            choice(128, "Back to the title", game.menu == 2);
            text(160, 108, world(game.number), 0xFFFFFF, 255, TRUE);
            lives(86);
            password_make(letters, &playerEntry, game.number, game.lives - nEaten); /* the mushrooms will be there again, with their lives */
            text(84, 69, "Password", 0xC0C0C0, 255, CENTER);
            password(180, 69, letters, 0);
            help();
        }
    } else if (game.state == G_TITLE) {
        static const char *const skills[] = { "It's-a me! Easy", "Let's-a go! Normal", "Bowser! Hard" };
        box(0, 240, 320, 240, 0, 90);
        print_text_centered(160, 167, "COIN OPERATED");
        if (game.typing) {
            text(160, 126, "Your password", 0xFFFFFF, 255, CENTER);
            password(160, 104, game.typed, game.typing);
            if (messageTime > 0) text(160, 80, messageText, 0xFF8060, 255, CENTER), messageTime--;
            text(160, 52, "Up, down: letter   Left, right: place", 0xC0C0C0, 255, CENTER);
            text(160, 36, "A: next   B: back   Start: play", 0xC0C0C0, 255, CENTER);
        } else {
            choice(128, skills[game.skill], game.menu == 0);
            choice(111, world(game.number), game.menu == 1);
            choice(94, "Password", game.menu == 2);
            if (game.menu < 2) text(80, 128 - 17 * game.menu, "<", 0xFFE060, 255, FALSE), text(232, 128 - 17 * game.menu, ">", 0xFFE060, 255, FALSE);
            if (game.stateTime & 16) text(160, 72, "Press Start", 0xFFFFFF, 255, TRUE);
            help();
        }
    } else if (game.state == G_TALLY) {
        u32 s = game.time / 30;
        box(0, 240, 320, 240, 0, 170);
        print_text_centered(160, 190, world(game.number));
        text(160, 172, "is clear!", 0xFFFFFF, 255, TRUE);
        row(140, "Foes", game.foesDone, game.foes, 10);
        row(122, "Extras", game.itemsDone, game.items, 25);
        row(104, "Secrets", game.secretsDone, game.secrets, 40);
        if (game.stateTime > 55) {
            static char t[] = "00:00";
            t[0] = '0' + s / 600 % 10, t[1] = '0' + s / 60 % 10, t[3] = '0' + s % 60 / 10, t[4] = '0' + s % 10;
            text(84, 86, "Time", 0xFFFFFF, 255, FALSE);
            text(190, 86, t, 0xFFFFFF, 255, FALSE);
        }
        if (game.stateTime > 55) {
            s32 n = next_level(game.exit == 2);
            if (n >= 0) {
                struct Player fresh;
                player_fresh(&fresh, n);
                password_make(letters, LEVELS[n].name[1] == LEVELS[game.number].name[1] ? &player : &fresh, n, game.lives);
                text(160, 66, "Password for the next world", 0xC0C0C0, 255, CENTER);
                password(160, 50, letters, 0);
            }
        }
        if (game.stateTime > 70 && game.stateTime & 16) text(160, 28, "Press A", 0xFFFFFF, 255, TRUE);
    } else if (game.state == G_END) { /* not while a picture fades out: then the state has 0x100 added */
        static const char *const ends[][3] = {
            { "WORLD 1 IS SAFE", "The Whomps are rubble. But the coins", "roll on, down to King Bob-omb." },
            { "WORLD 2 IS SAFE", "The king has lost his crown. Far below", "Bowser sits and counts his coins." },
            { "WORLD 3 IS SAFE", "Bowser ran, and took the last coins", "with him. After him, once more!" },
        };
        s32 e = LEVELS[game.number].name[1] - '1';
        s32 next = next_level(game.exit == 2) >= 0;
        box(0, 240, 320, 240, 0, 190);
        if (next || e < 3) {
            print_text_centered(160, 180, ends[e][0]);
            text(160, 142, ends[e][1], 0xFFFFFF, 255, CENTER);
            text(160, 126, ends[e][2], 0xFFFFFF, 255, CENTER);
            if (next) text(160, 98, "Your weapons stay behind.", 0xFFE060, 255, CENTER);
            else { /* each episode is an input file of its own */
                static char on[] = "Episode 0 goes on from here.";
                on[8] = '2' + e;
                text(160, 98, on, 0xFFE060, 255, CENTER);
            }
        } else {
            print_text_centered(160, 180, "THE END");
            text(160, 140, "All the coins are safe again.", 0xFFFFFF, 255, TRUE);
            text(160, 120, "Thank you for playing!", 0xFFE060, 255, TRUE);
        }
        if (game.stateTime > 60 && game.stateTime & 16) text(160, 60, "Press Start", 0xFFFFFF, 255, TRUE);
    }
    if (level_waits() >= 0) {
        static char t[] = "This world is on its way: 00%";
        s32 p = level_waits();
        t[26] = '0' + p / 10 % 10, t[27] = '0' + p % 10;
        box(40, 134, 240, 28, 0, 230);
        text(160, 113, stream_state() == STREAM_BROKEN ? "The data was damaged. Start again." : t, 0xFFE060, 255, CENTER);
    }
}
