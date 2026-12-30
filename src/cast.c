/* Who plays what. The tables come from tools/cast.json through tools/cast_c.py. */
#include "play.h"

/* ---- models that the game does not have: keys and flames in other colours ---- */
static Lights1 keyLights[2] = { gdSPDefLights1(8, 20, 0x40, 0x28, 0x58, 0xFF, 0x28, 0x28, 0x28), gdSPDefLights1(0x3F, 6, 4, 0xFF, 0x18, 0x10, 0x28, 0x28, 0x28) };
static Gfx keyList[2][3], greenList[24], greenFrames[8][3];
#define KEY(n) { GEO_SHADOW(SHADOW_CIRCLE_4_VERTS, 0x9B, 300), GEO_OPEN_NODE(), GEO_DISPLAY_LIST(LAYER_OPAQUE, SEG0(keyList[n])), GEO_CLOSE_NODE(), GEO_END() }
static const GeoLayout blueKeyGeo[] = KEY(0), redKeyGeo[] = KEY(1);
#define FRAME(n) GEO_DISPLAY_LIST(LAYER_TRANSPARENT, SEG0(greenFrames[n]))
static const GeoLayout greenFlameGeo[] = { GEO_NODE_START(), GEO_OPEN_NODE(), GEO_SWITCH_CASE(8, geo_switch_anim_state), GEO_OPEN_NODE(), FRAME(0), FRAME(1), FRAME(2), FRAME(3), FRAME(4), FRAME(5), FRAME(6), FRAME(7),
    GEO_CLOSE_NODE(), GEO_CLOSE_NODE(), GEO_END() };

/* a red shell that lies in the cartridge and that Mario 64 never shows, and a pair of Mario's gloves */
static Gfx redShellList[] = { gsDPPipeSync(), gsSPTexture(0, 0, 0, G_TX_RENDERTILE, G_OFF), gsDPSetCombineMode(G_CC_SHADE, G_CC_SHADE), gsSPNumLights(NUMLIGHTS_1), gsSPDisplayList(koopa_shell_seg8_dl_08027420), gsSPEndDisplayList() };
static const GeoLayout redShellGeo[] = { GEO_SHADOW(SHADOW_CIRCLE_4_VERTS, 0xC8, 70), GEO_OPEN_NODE(), GEO_SCALE(0x00, 16384), GEO_OPEN_NODE(), GEO_DISPLAY_LIST(LAYER_OPAQUE, SEG0(redShellList)), GEO_CLOSE_NODE(), GEO_CLOSE_NODE(), GEO_END() };
static const GeoLayout glovesGeo[] = { GEO_SHADOW(SHADOW_CIRCLE_4_VERTS, 0x9B, 100), GEO_OPEN_NODE(), GEO_SCALE(0x00, 16384), GEO_OPEN_NODE(),
    GEO_TRANSLATE_ROTATE_WITH_DL(LAYER_OPAQUE, -90, 0, 0, 0, 0, 90, mario_left_hand_open), GEO_TRANSLATE_ROTATE_WITH_DL(LAYER_OPAQUE, 90, 0, 0, 0, 0, 90, mario_right_hand_open),
    GEO_CLOSE_NODE(), GEO_CLOSE_NODE(), GEO_END() };

static void own_models(void) {
    Gfx *from = segmented_to_virtual((void *) flame_seg3_dl_0301B320), *frames = segmented_to_virtual((void *) flame_seg3_dl_0301B3B0);
    s32 i;
    for (i = 0; i < 2; i++) { /* the list of the game sets its light with the first two commands */
        gSPLight(&keyList[i][0], VIRTUAL_TO_PHYSICAL(&keyLights[i].l), 1);
        gSPLight(&keyList[i][1], VIRTUAL_TO_PHYSICAL(&keyLights[i].a), 2);
        gSPBranchList(&keyList[i][2], bowser_key_dl + 2);
    }
    for (i = 0; i < 24; i++) {
        greenList[i] = from[i];
        if (from[i].words.w0 >> 24 == (u8) G_SETENVCOLOR) greenList[i].words.w1 = 0x20FF30C8;
        if (from[i].words.w0 >> 24 == (u8) G_ENDDL) break;
    }
    for (i = 0; i < 8; i++) {
        greenFrames[i][0] = frames[3 * i];
        greenFrames[i][1] = frames[3 * i + 1];
        gSPBranchList(&greenFrames[i][2], VIRTUAL_TO_PHYSICAL(greenList));
    }
}

#include "cast_table.h"
const struct Kinds *kinds[T_COUNT];

/* Loads the two groups of models that this level needs next to the common ones, and makes the models. */
void cast_load(u32 set) {
    struct AllocOnlyPool *pool;
    s32 i, k;
    for (k = 0; k < 2; k++) {
        for (i = 0; i < ARRAY_COUNT(groups); i++) {
            u8 *models, *packedModels = arenaNext + 0x80000;
            if (groups[i].number != setGroups[set][k]) continue;
            rom_read(packedModels, (u32) groups[i].model, (groups[i].modelEnd - groups[i].model + 15) & ~15);
            models = arena(*(u32 *) (packedModels + 4));
            decompress(packedModels, models);
            set_segment_base_addr(k ? 0x06 : 0x05, models);
            load_segment(k ? 0x0D : 0x0C, groups[i].geo, groups[i].geoEnd, MEMORY_POOL_LEFT);
        }
    }
    own_models();
    pool = alloc_only_pool_init(main_pool_available() - sizeof(struct AllocOnlyPool), MEMORY_POOL_LEFT);
    for (i = 1; i < ARRAY_COUNT(geos); i++) {
        u32 g = geos[i].group;
        if (!g || g == setGroups[set][0] || g == setGroups[set][1]) gLoadedGraphNodes[i] = process_geo_layout(pool, (void *) geos[i].geo);
        else gLoadedGraphNodes[i] = NULL;
    }
    alloc_only_pool_resize(pool, pool->usedSpace);
    for (i = 0; i < T_COUNT; i++) kinds[i] = &base[i];
    for (i = 0; i < FOE_KINDS; i++) kinds[T_TROOPER + i] = &foes[set][i];
}
