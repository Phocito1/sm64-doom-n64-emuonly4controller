#pragma once
#include <ultra64.h>
#include "sm64.h"
#include "behavior_data.h"
#include "engine/behavior_script.h"
#include "engine/geo_layout.h"
#include "engine/graph_node.h"
#include "engine/level_script.h"
#include "engine/math_util.h"
#include "engine/surface_collision.h"
#include "audio/external.h"
#include "game/area.h"
#include "game/game_init.h"
#include "game/ingame_menu.h"
#include "game/level_update.h"
#include "game/main.h"
#include "game/mario.h"
#include "game/memory.h"
#include "game/object_helpers.h"
#include "game/object_list_processor.h"
#include "game/print.h"
#include "game/segment2.h"
#include "game/skybox.h"
#include "game/sound_init.h"
#include "game/spawn_object.h"
#include "game/spawn_sound.h"
#include "geo_commands.h"
#include "level_commands.h"
#include "model_ids.h"
#include "segment_symbols.h"
#include "segments.h"
#include "sounds.h"
#include "actors/common0.h"
#include "actors/common1.h"
#include "actors/group0.h"
#include "actors/group1.h"
#include "actors/group2.h"
#include "actors/group3.h"
#include "actors/group4.h"
#include "actors/group5.h"
#include "actors/group6.h"
#include "actors/group7.h"
#include "actors/group8.h"
#include "actors/group9.h"
#include "actors/group10.h"
#include "actors/group11.h"
#include "actors/group12.h"
#include "actors/group13.h"
#include "actors/group14.h"
#include "actors/group15.h"
#include "actors/group16.h"
#include "actors/group17.h"

/* The game turns addresses into pointers through its segment table. Segment 0 starts at 0x80000000 and reaches the Expansion Pak too. */
#define SEG0(p) ((void *) ((u8 *) (p) - 0x80000000))

/* not in the game's headers */
extern u16 sRenderedFramebuffer, sRenderingFramebuffer;
void alloc_pool(void);
void setup_game_memory(void);
void render_init(void);
void select_gfx_pool(void);
void read_controller_inputs(void);
void display_and_vsync(void);
extern OSMesgQueue gDmaMesgQueue;
extern OSIoMesg gDmaIoMesg;
extern OSMesg gMainReceivedMesg;

#define absf __builtin_fabsf
void decompress(const void *in, void *out); /* MIO0 */
void rom_read(void *dest, u32 rom, u32 size);

extern volatile u32 mailbox[9];
