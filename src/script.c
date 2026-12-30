/* Our level script, the scene, and the way through the game: title, worlds, tally, end. The same script runs for every level. */
#include "play.h"
#include "stream.h"

struct Game game;
#define MATRICES 0x40000
static u8 *matrices[2];
u32 renderStart, renderTime;
static u32 skyNow; /* the picture that is loaded: on the title screen game.number moves on without a new level */
void fast_mtxf_mul(Mat4 dest, Mat4 a, Mat4 b);
void fast_mtxf_to_mtx(Mtx *dest, Mat4 src);
Gfx *fast_create_shadow_below_xyz(f32 x, f32 y, f32 z, s16 size, u8 solidity, s8 type);
static struct Camera dummyCamera; /* some of the game's functions look at the area's camera */

static Gfx *geo_view(s32 context, struct GraphNode *node, void *mtx) {
    if (context == GEO_CONTEXT_RENDER) {
        struct GraphNodeCamera *c = (struct GraphNodeCamera *) node;
        vec3f_set(c->pos, view.x, view.z, -view.y);
        vec3f_set(c->focus, view.x + view.fx * 100, view.z, -(view.y + view.fy * 100));
        vec3f_copy(gLakituState.pos, c->pos);
        vec3f_copy(gLakituState.focus, c->focus);
    }
    return NULL;
}

static Gfx *geo_world(s32 context, struct GraphNode *node, void *mtx) {
    if (context != GEO_CONTEXT_RENDER || !worldList) return NULL;
    node->flags = (node->flags & 0xFF) | LAYER_OPAQUE << 8;
    return worldList;
}

static Gfx *geo_sky(s32 context, struct GraphNode *node, void *mtx) {
    static const u8 pictures[] = { 4, 6, 1, 9 }; /* the game's numbers of the four */
    if (context != GEO_CONTEXT_RENDER || !view.sky) return NULL;
    node->flags = (node->flags & 0xFF) | LAYER_FORCE << 8;
    return create_skybox_facing_camera(0, pictures[skyNow & 3], 90, view.x, view.z, -view.y, view.x + view.fx * 1000, view.z + 200, -(view.y + view.fy * 1000));
}

static Gfx *geo_weapon(s32 context, struct GraphNode *node, void *mtx) {
    u32 layer = ((struct GraphNodeGenerated *) node)->parameter;
    if (context != GEO_CONTEXT_RENDER) return NULL;
    node->flags = (node->flags & 0xFF) | layer << 8;
    return weapon_draw(layer);
}

const GeoLayout sceneGeo[] = {
    GEO_NODE_SCREEN_AREA(10, SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2, SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2),
    GEO_OPEN_NODE(),
        GEO_ZBUFFER(0),
        GEO_OPEN_NODE(),
            GEO_NODE_ORTHO(100),
            GEO_OPEN_NODE(),
                GEO_BACKGROUND_COLOR(0x0001),
                GEO_ASM(0, geo_sky),
            GEO_CLOSE_NODE(),
        GEO_CLOSE_NODE(),
        GEO_ZBUFFER(1),
        GEO_OPEN_NODE(),
            GEO_CAMERA_FRUSTUM(62, 12, 16000),
            GEO_OPEN_NODE(),
                GEO_ASM(LAYER_OPAQUE, geo_weapon),
                GEO_ASM(LAYER_ALPHA, geo_weapon),
                GEO_ASM(LAYER_TRANSPARENT, geo_weapon),
                GEO_CAMERA(0, 0, 0, 0, 0, 0, -100, geo_view),
                GEO_OPEN_NODE(),
                    GEO_ASM(0, geo_world),
                    GEO_RENDER_OBJ(),
                GEO_CLOSE_NODE(),
            GEO_CLOSE_NODE(),
        GEO_CLOSE_NODE(),
    GEO_CLOSE_NODE(),
    GEO_END(),
};

static void patch_call(void *old, void *new) {
    u32 *p = old;
    p[0] = 0x08000000 | ((u32) new >> 2 & 0x3FFFFFF);
    p[1] = 0;
    osWritebackDCache(p, 8);
    osInvalICache(p, 8);
}

/* The picture for the sky: the game's own, one for each episode. create_skybox_facing_camera takes it from segment 10. */
static void sky_load(u32 which) {
    static const struct { u8 *start, *end; } skies[] = {
        { _ccm_skybox_mio0SegmentRomStart, _ccm_skybox_mio0SegmentRomEnd }, { _bbh_skybox_mio0SegmentRomStart, _bbh_skybox_mio0SegmentRomEnd },
        { _bitfs_skybox_mio0SegmentRomStart, _bitfs_skybox_mio0SegmentRomEnd }, { _bits_skybox_mio0SegmentRomStart, _bits_skybox_mio0SegmentRomEnd },
    };
    load_segment_decompress(0x0A, skies[which & 3].start, skies[which & 3].end);
}

static s32 wanted_song(void) { return (game.state & 0xFF) == G_TITLE ? SONG_OURS : LEVELS[game.number].song; }

static s32 load(s16 arg, s32 reg) {
    const struct PackedLevel *p;
    if (!arenaBase) {
        arenaNext = (u8 *) (((u32) stream_end() + 63) & ~63);
        tiles_load(PACK->tiles, PACK->nTiles);
        matrices[0] = arena(MATRICES);
        matrices[1] = arena(MATRICES);
        songs_load();
        arenaBase = arenaNext;
        patch_engine();
        patch_call(do_cutscene_handler, overlay); /* called at the right moment, and there are no cutscenes here */
        patch_call(create_shadow_below_xyz, fast_create_shadow_below_xyz); /* our own, quicker ones of the three that cost most */
        patch_call(mtxf_mul, fast_mtxf_mul);
        patch_call(mtxf_to_mtx, fast_mtxf_to_mtx);
        game.skill = 1;
        game.lives = 4;
    }
    arenaNext = arenaBase;
    p = &LEVELS[game.number];
    level_load(packed + p->at, p->size);
    draw_level();
    sky_load(skyNow = p->sky);
    song(wanted_song());
    return 0;
}

static s32 begin(s16 arg, s32 reg) {
    cast_load(LEVELS[game.number].cast);
    load_area(1);
    gCurrentArea->camera = &dummyCamera;
    gCurrCreditsEntry = NULL;
    gMarioObject = NULL;
    gHudDisplay.flags = HUD_DISPLAY_NONE;
    game.time = game.stateTime = game.exit = game.paused = game.menu = game.leave = game.typing = 0;
    game.foes = game.items = game.secrets = game.foesDone = game.itemsDone = game.secretsDone = 0;
    player_start();
    messageTime = 0;
    world_start();
    mobs_start();
    game.keep = TRUE;
    view.light = 0;
    play_transition(WARP_TRANSITION_FADE_FROM_COLOR, 12, 0, 0, 0);
    return 0;
}

/* ---- from one level to the next ---- */

s32 find_level(u32 episode, u32 map) {
    s32 i;
    for (i = 0; i < PACK->nLevels; i++) if (LEVELS[i].name[1] == '0' + (char) episode && LEVELS[i].name[3] == '0' + (char) map) return i;
    return -1;
}

s32 next_level(s32 secret) {
    static const u8 from[5] = { 0, 3, 5, 6, 2 }; /* the level of each episode that hides the way to its ninth */
    s32 e = LEVELS[game.number].name[1] - '0', m = LEVELS[game.number].name[3] - '0', n;
    if (secret) n = find_level(e, 9);
    else if (m == 9) n = find_level(e, from[e] + 1);
    else if (m == 8) n = find_level(e + 1, 1);
    else n = find_level(e, m + 1);
    return n;
}

static void leave(s32 state) { /* fade out, then the script starts again */
    if (game.leave) return;
    game.leave = 16;
    game.state = state | 0x100;
    if (wanted_song() != song_now()) song(SONG_NONE);
    play_transition(WARP_TRANSITION_FADE_INTO_COLOR, 14, 0, 0, 0);
}

void level_exit(s32 secret) {
    if (game.exit || player.dead) return;
    game.exit = 1 + secret;
    game.stateTime = 0;
    sound_here(SOUND_MENU_STAR_SOUND_LETS_A_GO);
}

/* the last boss of its kind is gone */
void game_boss(u32 kind) {
    const char *n = LEVELS[game.number].name;
    u32 e = n[1] - '0', m = n[3] - '0', tag = LEVELS[game.number].bossTag;
    if (e == 1 && m == 8 && kind == T_BRUTE) boss_dead(tag, FALSE);
    if (e == 2 && m == 8 && kind == T_BOSS_KING) level_exit(FALSE);
    if (e == 3 && m == 8 && kind == T_BOSS_BOWSER) level_exit(FALSE);
    if (e == 4 && m == 6 && kind == T_BOSS_KING) boss_dead(tag, TRUE);
    if (e == 4 && m == 8 && kind == T_BOSS_BOWSER) boss_dead(tag, FALSE);
}

static s32 coming; /* the way out waits until the world has come in */

static void to_level(s32 number, s32 keep) {
    game.number = number;
    game.keep = keep;
    if (stream_ready(LEVELS[number].need)) leave(G_PLAY);
    else coming = TRUE;
}

s32 level_waits(void) { return coming ? (s32) stream_percent(LEVELS[game.number].need) : -1; }

static s32 held; /* the stick has to come back to the middle before it moves the choice again */
static s32 menu_move(s32 count) {
    struct Controller *c = &gControllers[0];
    s32 d = c->rawStickY > 40 || c->buttonDown & U_JPAD ? -1 : c->rawStickY < -40 || c->buttonDown & D_JPAD ? 1 : 0;
    if (d && !held) game.menu = (game.menu + d + count) % count, sound_here(SOUND_MENU_CHANGE_SELECT);
    held = d;
    return game.menu;
}

/* a direction that is held counts again and again after a while */
static s32 again(s32 d) {
    static s32 last, time;
    time = d == last ? time + 1 : 0;
    last = d;
    if (!d || (time && (time < 12 || time % 3))) return 0;
    sound_here(SOUND_MENU_CHANGE_SELECT);
    return d;
}

static s32 side_held(void) {
    struct Controller *c = &gControllers[0];
    return c->rawStickX > 40 || c->buttonDown & R_JPAD ? 1 : c->rawStickX < -40 || c->buttonDown & L_JPAD ? -1 : 0;
}

/* the password: up and down for the letter, left and right for the place */
static void type(void) {
    struct Controller *c = &gControllers[0];
    u8 *letter = &game.typed[game.typing - 1];
    s32 d = c->rawStickY > 40 || c->buttonDown & U_JPAD ? 1 : c->rawStickY < -40 || c->buttonDown & D_JPAD ? -1 : 0, n;
    d = again(d ? d : 2 * side_held());
    if (d == 1 || d == -1) *letter = (*letter + d) & 31;
    else game.typing = (game.typing - 1 + d / 2 + PASSWORD) % PASSWORD + 1;
    if (c->buttonPressed & B_BUTTON) {
        game.typing--;
        sound_here(SOUND_MENU_CHANGE_SELECT);
    } else if (c->buttonPressed & START_BUTTON || (c->buttonPressed & A_BUTTON && game.typing == PASSWORD)) {
        n = password_take(game.typed);
        if (n >= 0) {
            sound_here(SOUND_MENU_STAR_SOUND_OKEY_DOKEY);
            to_level(n, TRUE);
        } else {
            sound_here(SOUND_MENU_CAMERA_BUZZ);
            static char other[] = "That world is in episode 0";
            other[25] = '0' - 1 - n;
            message(n == -1 ? "No, this is not a password" : other);
        }
    } else if (c->buttonPressed & A_BUTTON) {
        game.typing++;
        sound_here(SOUND_MENU_CHANGE_SELECT);
    }
}

static void title(void) {
    s32 side, start = gControllers[0].buttonPressed & (START_BUTTON | A_BUTTON);
    player.yaw += 0x60; /* a slow look round behind the menu */
    view_update();
    if (game.typing) {
        type();
        return;
    }
    menu_move(3);
    side = game.menu < 2 ? again(side_held()) : 0;
    if (side && game.menu == 0) game.skill = (game.skill + side + 3) % 3;
    if (side && game.menu == 1) {
        game.number = (game.number + side + PACK->nLevels) % PACK->nLevels;
    }
    if (start && game.menu == 2) {
        sound_here(SOUND_MENU_CHANGE_SELECT);
        game.typing = 1;
        messageTime = 0;
    } else if (start) {
        sound_here(SOUND_MENU_STAR_SOUND_OKEY_DOKEY);
        game.lives = 4;
        to_level(game.number, FALSE);
    }
}

/* the first world says the rules, each once */
static void hints(void) {
    static s32 said;
    s32 i;
    if (game.time <= 1) said = 0;
    if (game.number != find_level(1, 1) || game.time < 80 || messageTime > 0 || said == 3) return;
    if (said == 0) message("Coins are your shots, and they heal you");
    if (said == 1) message("B opens doors. Hold R to sidestep");
    if (said == 2) { /* waits for the first foe that comes near */
        for (i = 0; i < mobsUsed; i++) {
            struct Mob *m = &mobs[i];
            if (m->state >= M_CHASE && m->state <= M_HURT && absf(m->body.x - player.body.x) + absf(m->body.y - player.body.y) < 1500) break;
        }
        if (i == mobsUsed) return;
        message("You can jump on their heads!");
    }
    said++;
    messageTime = 110;
}

static void play(void) {
    u32 pressed = gControllers[0].buttonPressed;
    if (pressed & START_BUTTON && !player.dead && !game.exit) {
        game.paused = !game.paused;
        game.menu = 0;
        held = TRUE; /* he may be walking */
        if (game.paused) song_quiet();
        else song_loud();
        sound_here(SOUND_MENU_PAUSE);
    }
    if (game.paused) {
        menu_move(3);
        if (pressed & A_BUTTON && game.menu == 1 && game.lives <= 0) {
            sound_here(SOUND_MENU_CAMERA_BUZZ);
        } else if (pressed & A_BUTTON) {
            if (game.menu == 1) game.lives--, to_level(game.number, KEEP_RETRY);
            if (game.menu == 2) leave(G_TITLE);
            game.paused = FALSE;
            song_loud();
        }
        return;
    }
    if (pressed & L_TRIG) player.map ^= 2, sound_here(player.map & 2 ? SOUND_MENU_MESSAGE_APPEAR : SOUND_MENU_MESSAGE_DISAPPEAR);
    game.time++;
    world_update();
    if (!game.exit) player_update();
    if (!player.dead) weapon_update();
    mobs_update();
    view_update();
    hints();
    if (game.exit && game.stateTime > 30) {
        game.state = G_TALLY;
        game.stateTime = 0;
        song(SONG_NONE);
        play_course_clear();
    }
    if (player.dead > 70 && pressed & (A_BUTTON | START_BUTTON)) {
        if (game.lives > 0) game.lives--, to_level(game.number, KEEP_RETRY);
        else leave(G_TITLE);
    }
}

static s32 update(s16 arg, s32 reg) {
    u32 t0 = osGetCount(), t1, t2;
    gGfxPoolEnd = matrices[gGlobalTimer & 1] + MATRICES; /* what the game puts at the end of its small command buffer goes to the Expansion Pak */
    if (game.leave) {
        if (--game.leave == 0) {
            game.state &= 0xFF;
            return 1;
        }
    } else if (coming) {
        if (stream_ready(LEVELS[game.number].need)) coming = FALSE, leave(G_PLAY);
    } else {
        game.stateTime++;
        switch (game.state) {
            case G_TITLE: title(); break;
            case G_PLAY: play(); break;
            case G_TALLY:
                if (game.stateTime == 150) song(SONG_TALLY);
                if (game.stateTime > 70 && gControllers[0].buttonPressed & (A_BUTTON | START_BUTTON)) {
                    s32 n = next_level(game.exit == 2);
                    if (n >= 0 && LEVELS[n].name[1] == LEVELS[game.number].name[1]) to_level(n, TRUE);
                    else game.state = G_END, game.stateTime = 0;
                    if (n < 0) song(SONG_END), sound_here(SOUND_MENU_THANK_YOU_PLAYING_MY_GAME);
                }
                break;
            case G_END: /* the end of an episode: the next one begins with nothing but the first cannon and its kit */
                if (game.stateTime > 60 && gControllers[0].buttonPressed & (A_BUTTON | START_BUTTON)) {
                    s32 n = next_level(game.exit == 2);
                    if (n >= 0) to_level(n, FALSE);
                    else game.number = 0, leave(G_TITLE);
                }
                break;
        }
    }
    t1 = osGetCount();
    draw_world();
    t2 = osGetCount();
    mobs_show();
    area_update_objects();
    renderStart = osGetCount();
    mailbox[6] = (t1 - t0) / 47 << 16 | (t2 - t1) / 47; /* microseconds: play, world */
    mailbox[7] = (renderStart - t2) / 47 << 16 | renderTime / 47; /* objects, the game's drawing */
    mailbox[2] = view.items;
    mailbox[3] = view.subs;
    mailbox[4] = view.vertices;
    mailbox[5] = view.commands;
    return 0;
}

/* INIT_LEVEL takes memory that CLEAR_LEVEL does not give back */
static s32 keep_pool(s16 arg, s32 reg) {
    if (arg) main_pool_push_state();
    else main_pool_pop_state();
    return 0;
}

const LevelScript levelScript[] = {
    CALL(1, keep_pool),
    INIT_LEVEL(),
    LOAD_MIO0(0x04, _group0_mio0SegmentRomStart, _group0_mio0SegmentRomEnd),
    LOAD_RAW(0x17, _group0_geoSegmentRomStart, _group0_geoSegmentRomEnd),
    LOAD_MIO0(0x03, _common1_mio0SegmentRomStart, _common1_mio0SegmentRomEnd),
    LOAD_RAW(0x16, _common1_geoSegmentRomStart, _common1_geoSegmentRomEnd),
    LOAD_MIO0(0x08, _common0_mio0SegmentRomStart, _common0_mio0SegmentRomEnd),
    LOAD_RAW(0x0F, _common0_geoSegmentRomStart, _common0_geoSegmentRomEnd),
    LOAD_RAW(0x13, _behaviorSegmentRomStart, _behaviorSegmentRomEnd),
    CALL(0, load),
    ALLOC_LEVEL_POOL(),
    AREA(1, SEG0(sceneGeo)),
    END_AREA(),
    FREE_LEVEL_POOL(),
    CALL(0, begin),
    CALL_LOOP(0, update),
    CLEAR_LEVEL(),
    CALL(0, keep_pool),
    SLEEP(2),
    JUMP(SEG0(levelScript)),
};
