# Cast and sounds

Which Mario 64 actor plays which Doom thing. All numbers are in `tools/cast.json`, this page explains them. Sizes are Mario units, 3 to a Doom unit.

How sure each statement is: **seen** = in the real engine in our changed ares, started from the saved state before the loader. **source** = read in the decompilation only. Nothing here has run on a console.

## Traps

1. **Groups in the main pool: group 12 (Bowser) must then be the first thing loaded.** `src/cast.c` now unpacks both groups into the Expansion Pak, which avoids this; it matters only for `LOAD_MIO0` or `load_segment_decompress`. That function needs the unpacked group and its packed copy at the same time: 405264 + 199728 bytes. With commons, behaviours, sky, group 5, group 6 in that order it returns NULL for both pairs with group 12 (levels E3M8 and E4M8), says nothing, and keeps the packed copy. The next `geo_obj_init_animation` then crashes. Moving it only in front of the segment 5 group is not enough. The order group 12, sky, commons, behaviours, segment 5 group works for all seven pairs. (seen, all three orders)
2. **Each trip through INIT_LEVEL loses 2080 bytes of the main pool.** It makes the object pool before it saves the state of the main pool, so CLEAR_LEVEL does not give it back. `src/script.c` has this too. It is not urgent there, because the big groups are no longer in the main pool, but it never comes back. Cure: `main_pool_push_state()` in a CALL before INIT_LEVEL, `main_pool_pop_state()` in a CALL after CLEAR_LEVEL. (seen in the test program: the free room fell by 2080 for each scene, and stays the same with the cure)
3. **`SOUND_GENERAL2_BOWSER_EXPLODE` never ends** until another sound of bank 8 or `stop_sound` ends it. It is not in the table. (seen)
4. **Object fields share their bytes.** `oSnufitBodyScale` and `oBowserRainbowLight` are both 0x1B2: a Bowser with the Snufit values shows rainbow colours. Set such fields only for their own actor. (seen)
5. **No animation set** (`curAnim` NULL): the model lies on its side. (seen: goomba, scuttlebug)
6. **oOpacity is 0 after spawning.** Boo, Bowser, caps and mist are then invisible, while the shadow stays. (seen: boo)
7. `obj_init_animation(obj, i)` takes the list of the *current* object. Use `geo_obj_init_animation(&obj->header.gfx, &list[i])`, segmented pointers are fine. (source; the second form seen)
8. **Culling** takes the height of the view for its width, and a radius of 300 that does not grow with the object. Big objects vanish at the left and right edge while still in view. Cure: an own geo layout around the actor's: `GEO_CULLING_RADIUS(1200), GEO_OPEN_NODE(), GEO_BRANCH(1, goomba_geo), GEO_CLOSE_NODE(), GEO_END()`. (source)
9. Shadows need a floor from `find_floor`. (source)

## Groups per level

On top of common0, common1 and group0, which are always there. The boss levels take other groups; these come from the cartridge and cost no payload.

| pair | levels | main pool left, if both groups are in it |
|---|---|---|
| 9+14 | E1M1 E1M2 E1M3 E1M4 E1M5 E1M6 E1M7 E1M8 E1M9 | 334992 |
| 9+17 | E2M1 E2M2 E2M3 E2M4 E2M5 E2M6 E2M7 E2M9 | 400736 |
| 3+17 | E2M8 E3M9 E4M2 E4M6 E4M7 | 396720 |
| 2+17 | E3M1 E3M2 E3M3 E3M4 E3M5 E3M6 E3M7 | 441696 |
| 2+12 | E3M8 | 121152 |
| 11+14 | E4M1 E4M3 E4M4 E4M5 E4M9 | 306528 |
| 11+12 | E4M8 | 51728 |

The last column was measured with the behaviours and one sky loaded, in the order of trap 1, before the models are made. The models of the test needed 11128 to 14156 bytes.

## Who plays whom

Actor and height. (s) = a stand-in, because the pair has no better one.

| Doom | 2+12 | 2+17 | 3+17 | 9+14 | 9+17 | 11+12 | 11+14 |
|---|---|---|---|---|---|---|---|
| 3004 zombieman | goomba 160 | goomba 160 | goomba 160 | goomba 160 | goomba 160 | goomba 160 | goomba 160 |
| 9 shotgun guy | chuckya 151 (s) | snufit 130 | snufit 130 | koopa 165 | snufit 130 | enemy_lakitu 150 | enemy_lakitu 150 |
| 3001 imp | flyguy 165 | flyguy 165 | flyguy 165 | flyguy 165 | flyguy 165 | flyguy 165 | flyguy 165 |
| 3002 demon | bully 166 | bully 166 | scuttlebug 121 | chain_chomp 166 | scuttlebug 121 | spiny 125 | spiny 125 |
| 58 spectre | bully 166 | bully 166 | scuttlebug 121 | boo 150 | boo 150 | spiny 125 | spiny 125 |
| 3006 lost soul | amp 100 | amp 100 | amp 100 | amp 100 | amp 100 | amp 100 | amp 100 |
| 3005 cacodemon | amp 165 (s) | mr_i 168 | mr_i 168 | amp 165 (s) | mr_i 168 | bubba 172 | bubba 172 |
| 3003 baron | chuckya 192 | chuckya 192 | chuckya 192 (s) | whomp 199 | chuckya 192 (s) | chuckya 192 (s) | whomp 199 |
| 16 cyberdemon | big_bully 331 | big_bully 331 | king_bobomb 329 | whomp 332 (s) | scuttlebug 330 (s) | chuckya 330 (s) | whomp 332 (s) |
| 7 spider mastermind | bowser 331 | scuttlebug 300 | scuttlebug 300 | chain_chomp 299 (s) | scuttlebug 300 | bowser 331 | chain_chomp 299 (s) |
| 2035 barrel | bobomb 110 | bobomb 110 | bobomb 110 | bobomb 110 | bobomb 110 | bobomb 110 | bobomb 110 |

Numbers for spawning. `y_offset` goes into `oGraphYOffset`, so that the object's position is on the floor. Animation numbers are places in the actor's list; `attack_at` is the frame of the shot.

| actor | as | scale | y_offset | radius | height | shot | animations | more |
|---|---|---|---|---|---|---|---|---|
| goomba | zombieman | 1.98 | 4 | 71 | 160 | enemy_shot | stand 0 walk 0 run 0 attack 0 |  |
| chuckya | shotgun guy | 0.95 | -1 | 91 | 151 | enemy_shot | stand 5 walk 4 run 4 attack 3 |  |
| flyguy | imp | 1.46 | 39 | 64 | 165 | fire | stand 0 walk 0 run 0 attack 0 |  |
| bully | demon | 1.0 | 1 | 60 | 166 | - | stand 0 walk 0 run 1 attack 1 |  |
| amp | lost soul | 1.27 | 95 | 57 | 100 | - | stand 0 walk 0 run 0 attack 0 |  |
| amp | cacodemon | 2.09 | 127 | 94 | 165 | marble | stand 0 walk 0 run 0 attack 0 |  |
| chuckya | baron | 1.21 | -1 | 116 | 192 | blue_fire | stand 5 walk 4 run 4 attack 3 |  |
| big_bully | cyberdemon | 1.0 | 2 | 119 | 331 | bomb | stand 0 walk 0 run 1 attack 3 |  |
| bowser | spider mastermind | 0.74 | 1 | 234 | 331 | bowser_fire | stand 12 walk 13 run 19 attack 6 attack_from 20 attack_at 30 hurt_anim 2 die_anim 16 |  |
| bobomb | barrel | 0.91 | 3 | 54 | 110 | - | - | oAnimState 1 and SOUND_AIR_BOBOMB_LIT_FUSE when it is hit, explosion soon after |
| snufit | shotgun guy | 1.73 | 94 | 109 | 130 | ball_small | - |  |
| mr_i | cacodemon | 0.84 | 30 | 84 | 168 | marble | - |  |
| scuttlebug | spider mastermind | 2.91 | 6 | 356 | 300 | ball | stand 0 walk 0 run 0 attack 0 |  |
| scuttlebug | demon | 1.17 | 2 | 143 | 121 | - | stand 0 walk 0 run 0 attack 0 |  |
| king_bobomb | cyberdemon | 0.89 | 0 | 182 | 329 | bomb | stand 5 walk 11 run 11 attack 9 attack_from 22 attack_at 31 hurt_anim 2 |  |
| koopa | shotgun guy | 1.8 | 1 | 123 | 165 | shell | stand 7 walk 9 run 1 attack 13 hurt_anim 5 die_anim 5 |  |
| chain_chomp | demon | 0.57 | 83 | 83 | 166 | - | stand 0 walk 0 run 0 attack 0 |  |
| boo | spectre | 1.25 | 84 | 106 | 150 | - | - | oOpacity 70, and 255 for a moment when it bites |
| whomp | baron | 0.42 | 2 | 109 | 199 | ball | stand 0 walk 0 run 0 attack 1 |  |
| whomp | cyberdemon | 0.7 | 4 | 181 | 332 | bomb | stand 0 walk 0 run 0 attack 1 |  |
| chain_chomp | spider mastermind | 1.03 | 150 | 150 | 299 | ball | stand 0 walk 0 run 0 attack 0 |  |
| scuttlebug | cyberdemon | 3.2 | 6 | 392 | 330 | bomb | stand 0 walk 0 run 0 attack 0 |  |
| enemy_lakitu | shotgun guy | 2.09 | -21 | 95 | 150 | spiny_ball | stand 1 walk 1 run 1 attack 2 attack_at 2 |  |
| spiny | demon | 1.69 | -29 | 75 | 125 | - | stand 0 walk 0 run 0 attack 0 |  |
| bubba | cacodemon | 0.22 | 123 | 135 | 172 | marble | - |  |
| chuckya | cyberdemon | 2.08 | -1 | 200 | 330 | bomb | stand 5 walk 4 run 4 attack 3 |  |

## Actors

Measured at scale 1 in the standing animation. bb = needs `obj_set_billboard`. Shadow: type, strength, size. The segments of a group are in the table of groups below.

| actor | geo layout | group | bb | bottom..top | radius | triangles | layers | shadow |
|---|---|---|---|---|---|---|---|---|
| goomba | goomba_geo | common0 |  | -2.2..78.8 | 35.8 | 144 | alpha opaque | CIRCLE_4_VERTS 150 100 |
| bobomb | black_bobomb_geo | common0 |  | -3.3..117.9 | 59.1 | 80 | alpha opaque | CIRCLE_4_VERTS 200 70 |
| bobomb_buddy | bobomb_buddy_geo | common0 |  | -3.3..117.9 | 59.1 | 80 | alpha opaque | CIRCLE_4_VERTS 200 70 |
| flyguy | flyguy_geo | common0 |  | -16.5..96.4 | 43.8 | 144 | opaque transparent | CIRCLE_4_VERTS 150 100 |
| chuckya | chuckya_geo | common0 |  | 0.7..159.4 | 96 | 44 | alpha opaque | CIRCLE_4_VERTS 150 100 |
| amp | dAmpGeo | common0 |  | -39..40 | 44.8 | 6 | alpha | CIRCLE_4_VERTS 200 100 |
| koopa_shell | koopa_shell_geo | common0 |  | 0..49 | 56 | 62 | opaque | CIRCLE_4_VERTS 200 70 |
| heart | heart_geo | common0 |  | -50..50 | 50 | 2 | transparent | CIRCLE_4_VERTS 100 100 |
| exclamation_box | exclamation_box_geo | common0 |  | 1..52 | 36.8 | 12 | opaque | SQUARE_PERMANENT 180 70 |
| metal_box | metal_box_geo | common0 |  | 0..307 | 217.8 | 12 | opaque | SQUARE_PERMANENT 180 70 |
| breakable_box | breakable_box_geo | common0 |  | 0..200 | 141.4 | 12 | opaque | SQUARE_PERMANENT 180 240 |
| bowling_ball | bowling_ball_geo | common0 | yes | -127.4..127.4 | 127.4 | 4 | alpha | CIRCLE_4_VERTS 200 280 |
| cannon_barrel | cannon_barrel_geo | common0 |  | -71..236 | 82 | 62 | opaque | none |
| yellow_coin | yellow_coin_geo | common1 | yes | 0..64 | 32 | 2 | alpha | CIRCLE_4_VERTS 180 50 |
| yellow_coin_no_shadow | yellow_coin_no_shadow_geo | common1 | yes | 0..64 | 32 | 2 | alpha | none |
| blue_coin | blue_coin_geo | common1 | yes | 0..100 | 50 | 2 | alpha | CIRCLE_4_VERTS 180 80 |
| red_coin | red_coin_geo | common1 | yes | 0..70 | 35 | 2 | alpha | CIRCLE_4_VERTS 180 80 |
| mushroom_1up | mushroom_1up_geo | common1 | yes | -30..31 | 31 | 2 | alpha | CIRCLE_4_VERTS 180 80 |
| star | star_geo | common1 |  | -50.2..61.5 | 64.2 | 24 | alpha opaque | CIRCLE_4_VERTS 155 100 |
| bowser_key | bowser_key_geo | common1 |  | -171..171 | 318.1 | 88 | opaque | CIRCLE_4_VERTS 155 300 |
| marios_cap | marios_cap_geo | common1 |  | 0..36 | 40.8 | 52 | opaque | CIRCLE_9_VERTS 180 75 |
| wing_cap | marios_wing_cap_geo | common1 |  | 0..68.5 | 74.7 | 60 | alpha opaque | CIRCLE_9_VERTS 180 75 |
| metal_cap | marios_metal_cap_geo | common1 |  | 0..36 | 40.8 | 52 | opaque | CIRCLE_9_VERTS 180 75 |
| winged_metal_cap | marios_winged_metal_cap_geo | common1 |  | 0..68.5 | 74.7 | 60 | alpha opaque | CIRCLE_9_VERTS 180 75 |
| cartoon_star | cartoon_star_geo | common1 |  | -52..160 | 116 | 8 | opaque | none |
| signpost | wooden_signpost_geo | common1 |  | -9.8..126 | 47.4 | 21 | opaque | CIRCLE_4_VERTS 200 60 |
| red_flame | red_flame_geo | common1 | yes | -25..25 | 25 | 2 | transparent | none |
| blue_flame | blue_flame_geo | common1 | yes | -25..25 | 25 | 2 | transparent | none |
| explosion | explosion_geo | common1 | yes | -128..128 | 128 | 2 | transparent | none |
| mist | mist_geo | common1 | yes | -25..25 | 25 | 2 | transparent | none |
| white_particle | white_particle_geo | common1 | yes | -15..15 | 15 | 2 | alpha | CIRCLE_4_VERTS 180 50 |
| bubbly_tree | bubbly_tree_geo | common1 | yes | -9..800 | 358 | 2 | alpha | none |
| spiky_tree | spiky_tree_geo | common1 | yes | 0..512 | 128 | 2 | alpha | none |
| snow_tree | snow_tree_geo | common1 | yes | 0..512 | 128 | 2 | alpha | none |
| palm_tree | palm_tree_geo | common1 | yes | 0..512 | 170 | 2 | alpha | none |
| purple_marble | purple_marble_geo | group0 | yes | 0..32 | 16 | 2 | alpha | none |
| sparkles | sparkles_geo | group0 | yes | 0..64 | 32 | 2 | alpha | none |
| smoke | smoke_geo | group0 | yes | 0..64 | 32 | 2 | transparent | none |
| bully | bully_geo | group2 |  | -1..164.6 | 59.5 | 54 | alpha opaque | CIRCLE_4_VERTS 200 70 |
| big_bully | bully_boss_geo | group2 |  | -2.1..329.3 | 119.1 | 54 | alpha opaque | CIRCLE_4_VERTS 200 210 |
| king_bobomb | king_bobomb_geo | group3 |  | -0.3..369.6 | 204.6 | 116 | alpha opaque | CIRCLE_4_VERTS 150 300 |
| boo | boo_geo | group9 |  | -55.2..64.8 | 85.2 | 62 | opaque | CIRCLE_4_VERTS 150 70 |
| enemy_lakitu | enemy_lakitu_geo | group11 |  | 19.6..91.4 | 45.3 | 164 | alpha opaque | CIRCLE_4_VERTS 150 100 |
| spiny | spiny_geo | group11 |  | 17.1..91 | 44.5 | 153 | opaque | CIRCLE_4_VERTS 150 100 |
| spiny_ball | spiny_ball_geo | group11 |  | -48.5..31.5 | 45.8 | 136 | opaque | CIRCLE_4_VERTS 150 100 |
| bubba | bubba_geo | group11 |  | -377..404 | 615 | 100 | opaque | none |
| bowser | bowser_geo | group12 |  | -1..446 | 315.8 | 1002 | opaque | CIRCLE_9_VERTS 155 400 |
| koopa | koopa_with_shell_geo | group14 |  | -0.3..91.3 | 68.1 | 360 | opaque | CIRCLE_4_VERTS 155 100 |
| koopa_no_shell | koopa_without_shell_geo | group14 |  | -0.3..91.3 | 68.1 | 352 | opaque | CIRCLE_4_VERTS 155 100 |
| whomp | whomp_geo | group14 |  | -5.1..468.8 | 258.8 | 60 | alpha opaque | RECTANGLE_HARDCODED_OFFSET + 1 180 0 |
| chain_chomp | chain_chomp_geo | group14 |  | -145.3..145.1 | 145.5 | 138 | alpha opaque | CIRCLE_4_VERTS 150 200 |
| mr_i | mr_i_geo | group17 | yes | 0..200 | 100 | 4 | alpha | CIRCLE_4_VERTS 155 200 |
| mr_i_iris | mr_i_iris_geo | group17 |  | -50..50 | 50 | 2 | alpha | none |
| snufit | snufit_geo | group17 |  | -37..38 | 62.9 | 104 | alpha opaque | CIRCLE_4_VERTS 150 100 |
| scuttlebug | scuttlebug_geo | group17 |  | -2..101 | 122.5 | 76 | alpha opaque | CIRCLE_4_VERTS 150 100 |
| swoop | swoop_geo | group17 |  | -7.5..74.3 | 68.6 | 50 | alpha opaque | CIRCLE_4_VERTS 150 100 |

### Animations

Actors that are not here have none.

| actor | list | number | what | frames |  |
|---|---|---|---|---|---|
| goomba | goomba_seg8_anims_0801DA4C | 0 | walk; the only one, also used standing (play it slowly) and fast when charging | 30 | loops |
| bobomb | bobomb_seg8_anims_0802396C | 0 | walk | 25 | loops |
|  |  | 1 | wriggle while carried (kicks its feet) | 10 | loops |
| bobomb_buddy | bobomb_seg8_anims_0802396C | 0 | walk | 25 | loops |
|  |  | 1 | wriggle while carried | 10 | loops |
| flyguy | flyguy_seg8_anims_08011A64 | 0 | fly, propeller turns, bobs 20 units up and down | 46 | loops |
| chuckya | chuckya_seg8_anims_0800C070 | 0 | grab: arms from below up over the head | 18 | loops |
|  |  | 1 | hold over the head, loop | 20 | loops |
|  |  | 2 | sway with the arms out, not used by the game | 15 | loops |
|  |  | 3 | throw, lets go at frame 18 | 29 | loops |
|  |  | 4 | roll along with the arms down, loop, what the game plays when it moves | 7 | loops |
|  |  | 5 | stand with the arms out, loop | 29 | loops |
| amp | dAmpAnimsList | 0 | sparks spin round the ball | 19 | loops |
| bully | bully_seg5_anims_0500470C | 0 | walk | 24 | loops |
|  |  | 1 | run, charge | 10 | loops |
|  |  | 2 | rears back on its heels, not used by the game | 22 | loops |
|  |  | 3 | hit, hops backwards | 12 | loops |
| big_bully | bully_seg5_anims_0500470C | 0 | walk | 24 | loops |
|  |  | 1 | run, charge | 10 | loops |
|  |  | 2 | rears back on its heels, not used by the game | 22 | loops |
|  |  | 3 | hit, hops backwards | 12 | loops |
| king_bobomb | king_bobomb_seg5_anims_0500FE30 | 0 | grab: arms forward | 24 | loops |
|  |  | 1 | walk with something held in front | 29 | loops |
|  |  | 2 | lies on its back, stunned, loop | 8 | loops |
|  |  | 3 | lies on its back, still | 4 | loops |
|  |  | 4 | stamps, foot down at frame 15 | 26 | loops |
|  |  | 5 | stand | 32 | loops |
|  |  | 6 | kicks and waves while carried | 16 | loops |
|  |  | 7 | land after a jump | 14 | once |
|  |  | 8 | jump, in the air | 8 | loops |
|  |  | 9 | throw: wind-up from frame 22, lets go at frame 31 | 49 | loops |
|  |  | 10 | gets up from its back | 26 | loops |
|  |  | 11 | walk | 29 | loops |
| enemy_lakitu | lakitu_enemy_seg5_anims_050144D4 | 0 | looks round, start value | 60 | loops |
|  |  | 1 | floats with empty hands, loop | 60 | loops |
|  |  | 2 | throw, lets go at frame 2 | 12 | loops |
|  |  | 3 | lifts the ball over its head, then holds the last frame | 11 | loops |
| spiny | spiny_seg5_anims_05016EAC | 0 | walk | 25 | loops |
| spiny_ball | spiny_egg_seg5_anims_050157E4 | 0 | curled up, hardly moves; without it the ball lies a little differently, nothing breaks | 100 | loops |
| bowser | bowser_seg6_anims_06057690 | 0 | stand up from lying on the belly | 44 | loops |
|  |  | 1 | the same, a little different | 40 | loops |
|  |  | 2 | lies on the belly, shakes | 30 | loops |
|  |  | 3 | falls on the belly (grabbed) | 36 | loops |
|  |  | 4 | broken, do not use | 100 | loops |
|  |  | 5 | falls forward and gets up | 76 | loops |
|  |  | 6 | breathe fire: head back, mouth open from frame 30 to 60 | 92 | loops |
|  |  | 7 | short hop | 45 | loops |
|  |  | 8 | land after a jump | 20 | loops |
|  |  | 9 | jump up | 16 | once |
|  |  | 10 | dance | 70 | loops |
|  |  | 11 | breathe fire upwards | 60 | loops |
|  |  | 12 | stand | 80 | loops |
|  |  | 13 | slow walk | 42 | loops |
|  |  | 14 | stop walking | 22 | loops |
|  |  | 15 | start walking | 44 | loops |
|  |  | 16 | falls on its back | 20 | once |
|  |  | 17 | lies on its back | 30 | once |
|  |  | 18 | start running | 23 | loops |
|  |  | 19 | run | 19 | loops |
|  |  | 20 | stop running | 18 | loops |
|  |  | 21 | slide after running | 17 | loops |
|  |  | 22 | quick breath | 20 | loops |
|  |  | 23 | waves its arms at an edge | 27 | loops |
|  |  | 24 | steps back from an edge | 15 | loops |
|  |  | 25 | flips over in the air | 45 | loops |
|  |  | 26 | stand up after a flip | 44 | loops |
| koopa | koopa_seg6_anims_06011364 | 0 | falls on its belly | 30 | loops |
|  |  | 1 | run | 22 | loops |
|  |  | 2 | slides on its belly | 22 | loops |
|  |  | 3 | run without shell, upright | 13 | loops |
|  |  | 4 | walk, slower arms | 22 | loops |
|  |  | 5 | falls forward and stays down, use it for being knocked over | 30 | loops |
|  |  | 6 | get up | 21 | loops |
|  |  | 7 | stand and look round | 60 | loops |
|  |  | 8 | get up, slowly | 26 | loops |
|  |  | 9 | walk | 30 | loops |
|  |  | 10 | stop walking | 14 | loops |
|  |  | 11 | start walking | 34 | loops |
|  |  | 12 | jump | 8 | once |
|  |  | 13 | land | 8 | loops |
| koopa_no_shell | koopa_seg6_anims_06011364 | 0 | falls on its belly | 30 | loops |
|  |  | 1 | run | 22 | loops |
|  |  | 2 | slides on its belly | 22 | loops |
|  |  | 3 | run without shell, upright | 13 | loops |
|  |  | 4 | walk, slower arms | 22 | loops |
|  |  | 5 | falls forward and stays down | 30 | loops |
|  |  | 6 | get up | 21 | loops |
|  |  | 7 | stand and look round | 60 | loops |
|  |  | 8 | get up, slowly | 26 | loops |
|  |  | 9 | walk | 30 | loops |
|  |  | 10 | stop walking | 14 | loops |
|  |  | 11 | start walking | 34 | loops |
|  |  | 12 | jump | 8 | once |
|  |  | 13 | land | 8 | loops |
| whomp | whomp_seg6_anims_06020A04 | 0 | walk | 50 | loops |
|  |  | 1 | raises its arms before it falls on you | 15 | once |
| chain_chomp | chain_chomp_seg6_anims_06025178 | 0 | bites, two bites in one loop, mouth widest at frame 11 | 20 | loops |
| scuttlebug | scuttlebug_seg6_anims_06015064 | 0 | walk | 50 | loops |
| swoop | swoop_seg6_anims_060070D0 | 0 | fly | 8 | loops |
|  |  | 1 | hang from the ceiling, wings half open | 50 | loops |

### Hidden inputs

Fields that the model reads. All are 0 after spawning.

| actor | inputs |
|---|---|
| goomba | oAnimState 0 eyes open, 1 eyes shut; stays 0 if you do nothing |
| bobomb | oAnimState 0 eyes open, 1 eyes shut; stays 0 if you do nothing |
| bobomb_buddy | oAnimState 0 eyes open, 1 eyes shut; stays 0 if you do nothing |
| chuckya | geo_update_held_mario_pos: moves the object in obj->prevObj; leave prevObj NULL (spawn_object does) |
| amp | oAnimState 0 without sparks, 1 with sparks; stays 0 if you do nothing |
| heart | flat card without billboard node; the game lets it spin (oFaceAngleYaw += oAngleVelYaw). Spin it, or give it the billboard flag |
| exclamation_box | oAnimState 0 red, 1 green, 2 blue, 3 yellow |
| breakable_box | oAnimState 0 cork box with faces, 1 box of cracked stone |
| yellow_coin | oAnimState 0..7 = one turn; add 1 a frame, the switch wraps it by itself |
| yellow_coin_no_shadow | oAnimState 0..7 = one turn |
| blue_coin | oAnimState 0..7 = one turn |
| red_coin | oAnimState 0..7 = one turn |
| star | spin it with oFaceAngleYaw |
| bowser_key | one colour (gold); red and blue need the small list in CAST.md, 'Coloured keys' |
| marios_cap | oOpacity: 255 solid, less = transparent; 0 (the value after spawning) = invisible. It also overwrites oAnimState |
| wing_cap | oOpacity like marios_cap |
| metal_cap | oOpacity like marios_cap |
| winged_metal_cap | oOpacity like marios_cap |
| cartoon_star | oAnimState 0 dark red, 1 dark green, 2 dark blue, 3 dark yellow, 4 bright yellow |
| red_flame | oAnimState 0..7 = flicker; the game adds 1 every second frame |
| blue_flame | oAnimState 0..7 = flicker |
| explosion | oAnimState 0..8, add 1 a frame and delete after 9 frames, or it starts again |
| mist | oOpacity: 0 (the value after spawning) = invisible; count down from 255 |
| sparkles | oAnimState 0..11 = one twinkle, add 1 a frame and delete after 12 |
| smoke | oAnimState 0..6 = the puff grows and thins out, delete after 7 |
| king_bobomb | geo_update_held_mario_pos: leave obj->prevObj NULL |
| boo | oOpacity: 0 (the value after spawning) = invisible, 40 the game's hidden ghost, 255 solid. It also overwrites oAnimState |
| enemy_lakitu | oAnimState 0 eyes open, 1 eyes shut; stays 0 if you do nothing; geo_update_projectile_pos_from_parent: carries the object in obj->prevObj in its hand; leave prevObj NULL, or set it to the ball it is going to throw |
| bubba | oAnimState 0 mouth shut, 1 mouth open; has no shadow node |
| bowser | oOpacity: 0 (the value after spawning) = invisible; set 255; geo_switch_bowser_eyes: uses oBowserEyesShut, oBowserEyesTimer, oAngleVelYaw, oMoveAngleYaw, oAngleToMario; all 0 is fine, it blinks by itself; geo_bits_bowser_coloring: oBowserRainbowLight (0x1B2, the same bytes as oSnufitBodyScale) 0 = normal light, else no lighting and rainbow colours; geo_update_body_rot_from_parent: leave obj->prevObj NULL; set obj->parentObj = obj is not needed for drawing |
| koopa | oAnimState 0 eyes open, 1 eyes shut; stays 0 if you do nothing |
| koopa_no_shell | oAnimState 0 eyes open, 1 eyes shut; stays 0 if you do nothing |
| mr_i | the white ball only. The iris is a second object, see 'Mr. I' in CAST.md |
| mr_i_iris | oAnimState 0..19 = blinks twice and stays open; 0 = open |
| snufit | geo_snufit_scale_body: oSnufitBodyScale, 1000 = normal, 0 (the value after spawning) = the red ball behind the face is missing, easy to overlook from the front; geo_snufit_move_mask: oSnufitXOffset 0, oSnufitYOffset -32, oSnufitZOffset 180, all 0 = the snout disappears inside the head |

### Mr. I

Two objects with the same scale s. The white ball `mr_i` is a billboard with its origin at the bottom. The iris `mr_i_iris` is no billboard: turn it with yaw and pitch towards the player and put it 100 * s in front of the ball's middle, with `oGraphYOffset` = the ball's + 100 * s. The shot starts 90 * s in front. (seen, with yaw only)

### Coloured keys

`bowser_key_dl` starts with two commands that set its lights. An own list replaces them. (seen in red, blue and gold)

```c
static Lights1 redLights = gdSPDefLights1(0x3F, 6, 4, 0xFF, 0x18, 0x10, 0x28, 0x28, 0x28);
static const Gfx redKeyList[] = { gsSPLight(&redLights.l, 1), gsSPLight(&redLights.a, 2), gsSPBranchList(bowser_key_dl + 2) };
static const GeoLayout redKeyGeo[] = { GEO_SHADOW(SHADOW_CIRCLE_4_VERTS, 0x9B, 300), GEO_OPEN_NODE(), GEO_DISPLAY_LIST(LAYER_OPAQUE, redKeyList), GEO_CLOSE_NODE(), GEO_END() };
```

Blue in the test: light 0x20 0x50 0xFF, a quarter of that as ambient.

### Green flame

The game has red and blue only, the colour is a command inside the list. Copy the list after common1 is loaded and change it. The switch then has 8 cases of 3 commands. (seen)

```c
Gfx *from = segmented_to_virtual(flame_seg3_dl_0301B320), *frames = segmented_to_virtual(flame_seg3_dl_0301B3B0);
for (i = 0; i < 24; i++) {
    greenList[i] = from[i];
    if (from[i].words.w0 >> 24 == (u8) G_SETENVCOLOR && i < 6) greenList[i].words.w1 = 0x20FF30C8;
    if (from[i].words.w0 >> 24 == (u8) G_ENDDL) break;
}
for (i = 0; i < 8; i++) {
    greenFrames[i][0] = frames[3 * i];
    greenFrames[i][1] = frames[3 * i + 1];
    gSPBranchList(&greenFrames[i][2], greenList);
}
```

## Weapons

Lists of display lists in view space (x right, y up, looking along -z) for a view 60 degrees high. Draw them from a GEO_ASM under the frustum but outside of GEO_CAMERA, one node for each layer; the near plane must be 12 to 15. For each part: `mtxf_rotate_zxy_and_translate` with position and rotation, `mtxf_scale_vec3f`, then the list. Rotations are in degrees (x, y, z). Keep the order: `mario_right_arm` sets the red lights that `mario_right_forearm_shared_dl` needs. Parts with positions are in `cast.json`. (seen, all eight, standing still; the movement in the last column has not been tried)

| weapon | Doom pickup | lists | triangles | movement |
|---|---|---|---|---|
| fist | always | mario_right_arm, mario_right_forearm_shared_dl, mario_right_hand_closed | 110 | punch: z - 25 and back within 8 frames |
| coin_pistol | always | mario_right_arm, mario_right_forearm_shared_dl, mario_right_hand_closed, cannon_barrel_seg8_dl_08006660, coin_seg3_dl_03007800 | 174 | kick: z + 6; the coin on top disappears for 4 frames |
| triple_coin_shot | 2001 | mario_right_arm, mario_right_forearm_shared_dl, mario_right_hand_closed, cannon_barrel_seg8_dl_08006660, coin_seg3_dl_03007800 | 302 | kick: z + 12, y - 3 |
| fast_coin_gun | 2002 | cannon_barrel_seg8_dl_08006660, coin_seg3_dl_03007800 | 74 | the ring of coins turns while it fires, 20 degrees a frame |
| bobomb_launcher | 2003 | cannon_barrel_seg8_dl_08006660, bobomb_seg8_dl_08022D08, bobomb_seg8_dl_08023480 | 82 | the bob-omb is gone until the next one is loaded |
| fire_gun | 2004 | cannon_barrel_seg8_dl_08006660, flame_seg3_dl_0301B500, flame_seg3_dl_0301B3B0 | 66 | flames: next picture every second frame, bigger while it fires |
| star_cannon | 2006 | cannon_barrel_seg8_dl_08006660, star_seg3_dl_0302B870, star_seg3_dl_0302BA18 | 86 | the star spins faster and faster for 25 frames, then it goes |
| spinning_shell | 2005 | mario_right_arm, mario_right_forearm_shared_dl, mario_right_hand_closed, koopa_shell_seg8_dl_08028B78 | 172 | the shell spins round y while the button is held |

## Shots and effects

| name | actor | scale | how |
|---|---|---|---|
| coin | yellow_coin_no_shadow | 0.5 | the player's shot; oAnimState + 1 a frame; oGraphYOffset -16 puts its middle on the line of fire |
| bobomb | bobomb | 0.45 | bob-omb launcher; tip it forward with oFaceAnglePitch, animation 1, explosion on impact |
| player_fire | blue_flame | 1.6 | fire gun; oAnimState + 1 every second frame |
| star | star | 0.8 | star cannon; spin oFaceAngleYaw by 0x1000 a frame |
| enemy_shot | purple_marble | 1.3 | goombas and chuckya; no coin, so that nobody takes it for his own shot or for something to pick up |
| fire | red_flame | 1.6 | imp; oAnimState + 1 every second frame |
| blue_fire | blue_flame | 2.2 | baron and its stand-ins |
| marble | purple_marble | 3 | cacodemon; the game's Mr. I shoots the same marble at scale 3; oGraphYOffset -48 centres it |
| shell | koopa_shell | 0.5 | spin oFaceAngleYaw by 0x1000 a frame |
| spiny_ball | spiny_ball | 0.8 | group 11 only; animation 0; spin oFaceAnglePitch; oGraphYOffset +6 |
| ball_small | bowling_ball | 0.12 | the game's Snufit shoots the same ball at scale 0.1 |
| ball | bowling_ball | 0.3 | whomp and the big spider; about 76 units across |
| bomb | bobomb | 0.8 | bosses; animation 1, explosion on impact |
| bowser_fire | red_flame | 4 | a fan of 3 to 5 at once |
| explosion | explosion | 1 | 9 frames: oAnimState = 0..8, scale 1 + frame / 9 (at our size 1.5 times that), then delete. Sound GENERAL2_BOBOMB_EXPLOSION through create_sound_spawner. Do not use bhvExplosion as it is: its camera shake works on Lakitu's camera and its hitbox looks for gMarioObject |
| wall_hit | sparkles | 0.7 | 12 frames, oAnimState + 1 a frame |
| enemy_hit | mist | 1.2 | oOpacity from 200 down by 40 a frame, scale + 0.2 a frame |
| smoke | smoke | 1.5 | 7 frames, rises 4 a frame |
| teleport | mist | 4 | 3 of them round the arriving object, oOpacity from 255 down by 20 a frame |

## Pickups

| Doom | what | actor | scale | y_offset | more |
|---|---|---|---|---|---|
| 2007 | 1 coin | yellow_coin | 1 | 10 |  |
| 2008 | shells: coins | red_coin | 0.8 | 10 |  |
| 2048 | box of bullets | blue_coin | 0.8 | 10 |  |
| 2049 | box of shells | red_coin | 1.4 | 10 |  |
| 2010 | 1 bob-omb | bobomb_buddy | 0.45 | 1 | animation 0 |
| 2046 | box of bob-ombs | bobomb_buddy | 0.8 | 3 | animation 0 |
| 2047 | fire | blue_flame | 1.4 | 45 |  |
| 17 | big fire | blue_flame | 2.6 | 75 |  |
| 8 | backpack | exclamation_box | 1.6 | 13 | oAnimState 2 |
| 2014 | health +1 | heart | 0.4 | 35 |  |
| 2011 | small heart | heart | 0.7 | 50 |  |
| 2012 | big heart | heart | 1.1 | 70 |  |
| 2013 | health +100 | mushroom_1up | 2 | 90 |  |
| 2015 | armour +1 | cartoon_star | 0.22 | 26 | oAnimState 4 |
| 2018 | armour: Mario's cap | marios_cap | 1.7 | 25 | oOpacity 255 |
| 2019 | big armour: winged metal cap | winged_metal_cap | 1.5 | 25 | oOpacity 255 |
| 2022 | invulnerable: star | star | 1 | 90 |  |
| 2023 | strength: wing cap | wing_cap | 1.6 | 25 | oOpacity 255 |
| 2024 | invisible: vanish cap | marios_cap | 1.7 | 25 | oOpacity 120 |
| 2025 | walk on slime and lava: metal cap | metal_cap | 1.8 | 25 | oOpacity 255 |
| 2026 | map: signpost | signpost | 0.8 | 8 |  |
| 2045 | light | exclamation_box | 1.6 | 13 | oAnimState 3 |
| 2001 | triple coin shot | cannon_barrel | 0.3 | 21 | icon red_coin, icon_scale 0.8 |
| 2002 | fast coin gun | cannon_barrel | 0.3 | 21 | icon blue_coin, icon_scale 0.6 |
| 2003 | bob-omb launcher | cannon_barrel | 0.4 | 28 | icon bobomb_buddy, icon_scale 0.5 |
| 2004 | fire gun | cannon_barrel | 0.3 | 21 | icon blue_flame, icon_scale 1.6 |
| 2005 | spinning shell | koopa_shell | 1.2 | 15 |  |
| 2006 | star cannon | cannon_barrel | 0.4 | 28 | icon star, icon_scale 0.7 |
| 5 | blue key | bowser_key | 0.32 | 95 | colour blue |
| 40 | blue key | bowser_key | 0.32 | 95 | colour blue |
| 13 | red key | bowser_key | 0.32 | 95 | colour red |
| 38 | red key | bowser_key | 0.32 | 95 | colour red |
| 6 | yellow key | bowser_key | 0.32 | 95 | colour gold, the game's own |
| 39 | yellow key | bowser_key | 0.32 | 95 | colour gold, the game's own |

`icon` = a second object above the first, its middle about 100 above the floor.

## Decorations

| Doom | model | scale (x y z) | y_offset | on top: actor, scale, y_offset | more |
|---|---|---|---|---|---|
| 44 | cannon_barrel | 0.62 | 44 | blue_flame 2.4 at 220 | colour blue |
| 45 | cannon_barrel | 0.62 | 44 | blue_flame 2.4 at 220 | colour green |
| 46 | cannon_barrel | 0.62 | 44 | red_flame 2.4 at 220 | colour red |
| 55 | cannon_barrel | 0.34 | 24 | blue_flame 1.7 at 126 | colour blue |
| 56 | cannon_barrel | 0.34 | 24 | blue_flame 1.7 at 126 | colour green |
| 57 | cannon_barrel | 0.34 | 24 | red_flame 1.7 at 126 | colour red |
| 2028 | cannon_barrel | 0.4 | 28 | white_particle 2.4 at 159 |  |
| 34 | red_flame | 0.7 | 18 | - |  |
| 35 | cannon_barrel | 0.45 | 32 | red_flame 1.2 at 153 |  |
| 43 | spiky_tree | 0.35 | 0 | - |  |
| 54 | bubbly_tree | 0.7 | 6 | - |  |
| 47 | spiky_tree | 0.2 | 0 | - |  |
| 48 | metal_box | 0.25 x 1.25 x 0.25 | 0 | - |  |
| 30 | metal_box | 0.25 x 0.55 x 0.25 | 0 | - |  |
| 31 36 | metal_box | 0.25 x 0.35 x 0.25 | 0 | - |  |
| 32 | breakable_box | 0.35 x 0.8 x 0.35 | 0 | - |  |
| 33 37 | breakable_box | 0.35 x 0.55 x 0.35 | 0 | - |  |
| 41 42 | metal_box | 0.25 x 0.4 x 0.25 | 0 | white_particle 1.8 at 150 |  |
| 25 26 27 28 29 | signpost | 1.2 | 12 | - |  |
| 10 12 15 18 19 21 | goomba | 2 x 0.3 x 2 | 1 | - | corpse True |
| 20 | flyguy | 1.7 x 0.3 x 1.7 | 5 | - | corpse True |
| 22 | amp | 2 x 0.3 x 2 | 12 | - | corpse True |
| 49 50 51 52 53 59 60 61 62 63 | goomba | 1.6 | -4 | - | hangs True, oFaceAngleRoll 0x8000, at the ceiling |
| 23 24 | left out |  |  |  |  |

Corpses are the actor pressed flat with `obj_scale_xyz`. This works for billboards too, they take the scale of the object only.

## Sounds

`play_sound(bits, pos)`. `pos` points to three floats in camera space and is read again while the sound plays, so it must stay valid: `gGlobalSoundSource` = in the middle at full volume, `obj->header.gfx.cameraToObject` for objects, `create_sound_spawner(bits)` for objects that vanish at once. No bank has to be loaded, all effects belong to one sequence. (source)

Each of the ten banks (first digit of the value) plays one sound at a time; a new one of the same or higher priority replaces it. Sounds marked *continuous* must be asked for again every frame. Loudness falls with `sLevelAcousticReaches[gCurrLevelNum]` and echo comes from `sLevelAreaReverbs`. (source)

Seconds: until it is quiet, measured in the engine at `gGlobalSoundSource` with the music off and silence between the sounds. Continuous ones were asked for during 20 frames.

| event | constant | value | position | seconds | note |
|---|---|---|---|---|---|
| coin_shot | SOUND_GENERAL_COIN_SPURT | 0x38300081 | gGlobalSoundSource | 0.6 |  |
| triple_shot | SOUND_GENERAL_RACE_GUN_SHOT | 0x314D4081 | gGlobalSoundSource | 0.9 |  |
| fast_shot | SOUND_GENERAL_COIN_SPURT | 0x38300081 | gGlobalSoundSource | 0.6 |  |
| bobomb_shot | SOUND_OBJ_CANNON4 | 0x50254081 | gGlobalSoundSource | 1.1 |  |
| fire_shot | SOUND_OBJ_FLAME_BLOWN | 0x50558081 | gGlobalSoundSource | 0.9 |  |
| star_shot | SOUND_OBJ_POUNDING_CANNON | 0x501A5081 | gGlobalSoundSource | 1.4 |  |
| empty | SOUND_MENU_CAMERA_BUZZ | 0x700E0081 | gGlobalSoundSource | 0.3 | the game's own 'you cannot do that' |
| punch | SOUND_MARIO_PUNCH_YAH | 0x241E8081 | gGlobalSoundSource | 0.8 | take turns with MARIO_PUNCH_WAH and MARIO_PUNCH_HOO |
| punch_hits | SOUND_ACTION_HIT | 0x0444C081 | gGlobalSoundSource | 1.4 |  |
| shell_saw | SOUND_MOVING_SLIDE_DOWN_POLE | 0x14110001 | gGlobalSoundSource | 1.2 | continuous |
| weapon_up | SOUND_ACTION_SIDE_FLIP_UNK | 0x045A8081 | gGlobalSoundSource | 0.9 |  |
| wall_hit | SOUND_ACTION_METAL_STEP | 0x042A9081 | the object's gfx.cameraToObject | 0.8 | quiet; leave it out when many shots land |
| explosion | SOUND_GENERAL2_BOBOMB_EXPLOSION | 0x802E2081 | create_sound_spawner | 1.7 |  |
| big_explosion | SOUND_GENERAL_BOWSER_BOMB_EXPLOSION | 0x312F0081 | create_sound_spawner | 2.2 | star cannon, bosses |
| barrel_fuse | SOUND_AIR_BOBOMB_LIT_FUSE | 0x60086001 | the object's gfx.cameraToObject | 1.2 | continuous; only when the barrel is about to go off, 13 barrels hissing at once is too much |
| player_hurt | SOUND_MARIO_ATTACKED | 0x240AFF81 | gGlobalSoundSource | 1.0 |  |
| player_hurt_little | SOUND_MARIO_OOOF2 | 0x240BD081 | gGlobalSoundSource | 1.1 | slime, small hits |
| player_burnt | SOUND_MARIO_ON_FIRE | 0x2414A081 | gGlobalSoundSource | 2.7 | lava, fire |
| player_dies | SOUND_MARIO_DYING | 0x2415FF81 | gGlobalSoundSource | 1.9 |  |
| jump | SOUND_MARIO_YAH_WAH_HOO | 0x24008081 | gGlobalSoundSource | 0.8 | add 0x10000 * (0, 1 or 2) for one of three voices |
| land_hard | SOUND_MARIO_OOOF | 0x240B8081 | gGlobalSoundSource | 1.1 |  |
| step | SOUND_ACTION_TERRAIN_STEP | 0x06108081 | gGlobalSoundSource | 0.4 | add the terrain sound, for example SOUND_TERRAIN_STONE << 16 |
| stomp | SOUND_ACTION_BOUNCE_OFF_OBJECT | 0x0459B081 | gGlobalSoundSource | 0.9 | jumping on an enemy |
| no_way | SOUND_MARIO_UH2 | 0x2413D081 | gGlobalSoundSource | 0.7 | door without its key, dead wall |
| take_coin | SOUND_GENERAL_COIN | 0x38118081 | gGlobalSoundSource | 1.1 | same bank as the shots: whoever comes last cuts the other. MENU_COLLECT_RED_COIN does not have that problem |
| take_ammo | SOUND_MENU_COLLECT_RED_COIN | 0x78289081 | gGlobalSoundSource | 1.1 | add 0x10000 * 0..7 for a higher note |
| take_health | SOUND_GENERAL_HEART_SPIN | 0x3064C081 | gGlobalSoundSource | 1.3 |  |
| take_big_health | SOUND_GENERAL_COLLECT_1UP | 0x3058FF81 | gGlobalSoundSource | 1.4 |  |
| take_armour | SOUND_MENU_EXIT_PIPE | 0x7017A081 | gGlobalSoundSource | 1.6 |  |
| take_weapon | SOUND_MENU_STAR_SOUND | 0x701EFF81 | gGlobalSoundSource | 1.4 | with MARIO_HERE_WE_GO |
| take_weapon_voice | SOUND_MARIO_HERE_WE_GO | 0x240C8081 | gGlobalSoundSource | 1.8 |  |
| take_power | SOUND_MARIO_YAHOO | 0x24048081 | gGlobalSoundSource | 1.3 |  |
| take_key | SOUND_GENERAL2_BOWSER_KEY | 0x80610081 | gGlobalSoundSource | 3.9 |  |
| door_opens | SOUND_GENERAL_OPEN_IRON_DOOR | 0x3006C081 | the object's gfx.cameraToObject | 1.3 |  |
| door_closes | SOUND_GENERAL_CLOSE_IRON_DOOR | 0x3007C081 | the object's gfx.cameraToObject | 1.0 |  |
| fast_door_opens | SOUND_GENERAL_STAR_DOOR_OPEN | 0x304EC081 | the object's gfx.cameraToObject | 1.2 |  |
| fast_door_closes | SOUND_GENERAL_STAR_DOOR_CLOSE | 0x304FC081 | the object's gfx.cameraToObject | 1.3 |  |
| key_door | SOUND_GENERAL_DOOR_TURN_KEY | 0x303B0081 | gGlobalSoundSource | 0.7 | together with door_opens; other bank would be better, so start it 10 frames earlier |
| lift_starts | SOUND_GENERAL_ELEVATOR_MOVE | 0x305B0081 | the object's gfx.cameraToObject | 0.7 |  |
| lift_moves | SOUND_ENV_ELEVATOR1 | 0x40020001 | the object's gfx.cameraToObject | 1.3 | continuous; while it moves |
| floor_moves | SOUND_ENV_ELEVATOR2 | 0x40080001 | the object's gfx.cameraToObject | 1.2 | continuous; floors and ceilings that move slowly |
| lift_stops | SOUND_GENERAL_METAL_POUND | 0x306B8081 | the object's gfx.cameraToObject | 1.4 |  |
| crusher | SOUND_OBJ_THWOMP | 0x500CA081 | the object's gfx.cameraToObject | 1.2 |  |
| switch | SOUND_GENERAL2_PURPLE_SWITCH | 0x803EC081 | the object's gfx.cameraToObject | 0.9 |  |
| exit_switch | SOUND_GENERAL_ACTIVATE_CAP_SWITCH | 0x30008081 | gGlobalSoundSource | 1.7 |  |
| teleport | SOUND_ACTION_TELEPORT | 0x0457C081 | gGlobalSoundSource | 1.2 | the player |
| teleport_other | SOUND_OBJ2_BOWSER_TELEPORT | 0x90668081 | the object's gfx.cameraToObject | 1.5 | an enemy |
| secret | SOUND_GENERAL2_RIGHT_ANSWER | 0x806AA081 | gGlobalSoundSource | 1.0 | the game's own 'solved' tune |
| level_done | SOUND_MENU_STAR_SOUND_LETS_A_GO | 0x7024FF81 | gGlobalSoundSource | 1.5 | stop the music first |
| level_done_boss | SOUND_MENU_THANK_YOU_PLAYING_MY_GAME | 0x701FFF81 | gGlobalSoundSource | 2.5 | after E4M8 |
| menu_move | SOUND_MENU_CHANGE_SELECT | 0x7000F881 | gGlobalSoundSource | 0.4 |  |
| menu_select | SOUND_MENU_CLICK_FILE_SELECT | 0x70110081 | gGlobalSoundSource | 0.3 |  |
| menu_back | SOUND_MENU_CAMERA_ZOOM_OUT | 0x70070081 | gGlobalSoundSource | 0.6 |  |
| pause | SOUND_MENU_PAUSE | 0x7002FF81 | gGlobalSoundSource | 0.8 |  |
| tally_tick | SOUND_GENERAL_SHORT_STAR | 0x30160091 | gGlobalSoundSource | 0.9 | counting up at the end of a level |
| boss_appears | SOUND_OBJ_BOWSER_LAUGH | 0x50388081 | gGlobalSoundSource | 3.5 |  |
| boss_bursts | SOUND_GENERAL_WALL_EXPLOSION | 0x300F0081 | create_sound_spawner | 1.7 | not GENERAL2_BOWSER_EXPLODE: that one never ends by itself |

Enemies, all at the object's position. Every name starts with `SOUND_`; loop and breath are continuous.

| actor | sees you | shoots or bites | hurt | dies | more |
|---|---|---|---|---|---|
| goomba | OBJ_GOOMBA_ALERT 0x502F0081 | OBJ_SNUFIT_SHOOT 0x504D0081 | OBJ_STOMPED 0x50308081 | OBJ_ENEMY_DEATH_HIGH 0x5060B081 |  |
| chuckya | OBJ_KING_BOBOMB_TALK 0x50410081 | OBJ_UNKNOWN4 0x501EA081 | OBJ2_LARGE_BULLY_ATTACKED 0x90570081 | OBJ_CHUCKYA_DEATH 0x516E0081 | loop: AIR_CHUCKYA_MOVE 0x600A4001 |
| flyguy | OBJ_BOO_LAUGH_SHORT 0x500B0081 | OBJ_FLAME_BLOWN 0x50558081 | OBJ_STOMPED 0x50308081 | OBJ_KOOPA_FLYGUY_DEATH 0x5063B081 |  |
| bully | OBJ_BULLY_WALKING 0x50366081 | OBJ_BULLY_WALK 0x501B3081 | OBJ2_BULLY_ATTACKED 0x901C0081 | OBJ_BULLY_EXPLODE 0x5018A081 |  |
| amp | GENERAL_ENEMY_ALERT1 0x306F3081 | OBJ2_PIRANHA_PLANT_BITE 0x90105081 | OBJ_BOO_BOUNCE_TOP 0x500A0081 | OBJ_ENEMY_DEFEAT_SHRINK 0x50744081 | loop: AIR_AMP_BUZZ 0x60034001 |
| big_bully | OBJ_BOWSER_LAUGH 0x50388081 | OBJ_POUNDING_CANNON 0x501A5081 | OBJ2_LARGE_BULLY_ATTACKED 0x90570081 | OBJ_KING_WHOMP_DEATH 0x5147C081 |  |
| bowser | OBJ_BOWSER_LAUGH 0x50388081 | OBJ_FLAME_BLOWN 0x50558081 | OBJ2_BOWSER_ROAR 0x90040081 | OBJ_BOWSER_DEFEATED 0x50060081 | breath: AIR_BOWSER_SPIT_FIRE 0x60000001 |
| snufit | GENERAL_ENEMY_ALERT1 0x306F3081 | OBJ_SNUFIT_SHOOT 0x504D0081 | OBJ_STOMPED 0x50308081 | OBJ_SNUFIT_SKEETER_DEATH 0x5072C081 |  |
| mr_i | OBJ2_MRI_SPINNING 0x906B0081 | OBJ_MRI_SHOOT 0x50010081 | OBJ_EYEROK_SHOW_EYE 0x524B0081 | OBJ_MRI_DEATH 0x50140081 |  |
| scuttlebug | OBJ2_SCUTTLEBUG_ALERT 0x90444081 | OBJ2_PIRANHA_PLANT_BITE 0x90105081 | OBJ2_BULLY_ATTACKED 0x901C0081 | OBJ_DYING_ENEMY1 0x50244081 |  |
| king_bobomb | OBJ_KING_BOBOMB_TALK 0x50410081 | OBJ_UNKNOWN4 0x501EA081 | OBJ2_KING_BOBOMB_DAMAGE 0x91424081 | OBJ_KING_WHOMP_DEATH 0x5147C081 |  |
| koopa | OBJ_KOOPA_TALK 0x503DA081 | OBJ_EVIL_LAKITU_THROW 0x50222081 | OBJ_KOOPA_DAMAGE 0x503EA081 | OBJ_ENEMY_DEATH_LOW 0x5061B081 |  |
| chain_chomp | GENERAL_CHAIN_CHOMP1 0x30390081 | GENERAL_CHAIN_CHOMP2 0x303A0081 | OBJ2_BULLY_ATTACKED 0x901C0081 | GENERAL_WALL_EXPLOSION 0x300F0081 |  |
| boo | OBJ_BOO_LAUGH_SHORT 0x500B0081 | OBJ_BOO_LAUGH_LONG 0x50480081 | OBJ_BOO_BOUNCE_TOP 0x500A0081 | OBJ_DYING_ENEMY1 0x50244081 |  |
| whomp | OBJ2_WHOMP_SOUND_SHORT 0x935AC081 | OBJ_WHOMP 0x50166081 | OBJ_KING_BOBOMB 0x50168081 | OBJ_KING_WHOMP_DEATH 0x5147C081 |  |
| enemy_lakitu | GENERAL_ENEMY_ALERT1 0x306F3081 | OBJ_EVIL_LAKITU_THROW 0x50222081 | OBJ_WIGGLER_ATTACKED 0x50706081 | OBJ_ENEMY_DEATH_LOW 0x5061B081 | loop: AIR_LAKITU_FLY 0x60028001 |
| spiny | OBJ_GOOMBA_ALERT 0x502F0081 | OBJ_SPINY_UNK59 0x50591081 | OBJ2_BULLY_ATTACKED 0x901C0081 | OBJ_POKEY_DEATH 0x5063C081 |  |
| bubba | OBJ_BUBBA_CHOMP 0x50734081 | OBJ_FLAME_BLOWN 0x50558081 | OBJ_WIGGLER_ATTACKED 0x50706081 | OBJ_SNUFIT_SKEETER_DEATH 0x5072C081 |  |

## Loading groups and making models

A group is two segments: models and animations (packed, MIO0) and geo layouts (plain). Both must be there before a model is made.

| script command | what it does (`src/engine/level_script.c`) | the same from C |
|---|---|---|
| LOAD_MIO0(seg, start, end) | unpacks to the left side of the main pool and sets the segment; the packed copy lies on the right side meanwhile | `load_segment_decompress(seg, start, end)`, NULL = no room |
| LOAD_RAW(seg, start, end) | plain copy | `load_segment(seg, start, end, MEMORY_POOL_LEFT)` |
| LOAD_MODEL_FROM_GEO(id, geo) | makes the graph nodes in the level pool, id below 256 | `gLoadedGraphNodes[id] = process_geo_layout(pool, geo)` |
| LOAD_MODEL_FROM_DL(id, dl, layer) | one display list as a model | `init_graph_node_display_list(pool, 0, layer, dl)` |
| ALLOC_LEVEL_POOL / FREE_LEVEL_POOL | takes the whole rest of the main pool / gives back what was not used | own pool from `alloc_only_pool_init(size, MEMORY_POOL_LEFT)`, then `alloc_only_pool_resize(pool, pool->usedSpace)` |

The level pool of the script is static, C code needs its own. After ALLOC_LEVEL_POOL there is no room for groups until FREE_LEVEL_POOL.

```c
load_segment_decompress(0x05, _group9_mio0SegmentRomStart, _group9_mio0SegmentRomEnd);
load_segment(0x0C, _group9_geoSegmentRomStart, _group9_geoSegmentRomEnd, MEMORY_POOL_LEFT);
pool = alloc_only_pool_init(24000, MEMORY_POOL_LEFT);
gLoadedGraphNodes[1] = process_geo_layout(pool, (void *) boo_geo);

o = spawn_object_at_origin(parent, 0, 1, SEG0(ourBehaviour)); /* parent->header.gfx.areaIndex must be the current area */
o->oPosX = x, o->oPosY = floor, o->oPosZ = z;
o->oGraphYOffset = 84;   /* needs OBJ_FLAG_UPDATE_GFX_POS_AND_ANGLE in oFlags */
o->oOpacity = 255;
obj_scale(o, 1.25f);
if (billboard) obj_set_billboard(o);
if (list) geo_obj_init_animation(&o->header.gfx, &((struct Animation **) list)[i]);
```

| group | segments | symbols | unpacked | packed | geo |
|---|---|---|---|---|---|
| common0 | 0x08 0x0F | _common0_mio0SegmentRom, _common0_geoSegmentRom + Start, End | 166896 | 59088 | 2880 |
| common1 | 0x03 0x16 | _common1_mio0SegmentRom, _common1_geoSegmentRom + Start, End | 209672 | 96656 | 4192 |
| group0 | 0x04 0x17 | _group0_mio0SegmentRom, _group0_geoSegmentRom + Start, End | 217976 | 78432 | 11824 |
| group1 | 0x05 0x0C | _group1_mio0SegmentRom, _group1_geoSegmentRom + Start, End | 86880 | 32880 | 1040 |
| group2 | 0x05 0x0C | _group2_mio0SegmentRom, _group2_geoSegmentRom + Start, End | 24960 | 7696 | 688 |
| group3 | 0x05 0x0C | _group3_mio0SegmentRom, _group3_geoSegmentRom + Start, End | 69792 | 26800 | 832 |
| group4 | 0x05 0x0C | _group4_mio0SegmentRom, _group4_geoSegmentRom + Start, End | 81200 | 41728 | 640 |
| group5 | 0x05 0x0C | _group5_mio0SegmentRom, _group5_geoSegmentRom + Start, End | 83536 | 48352 | 1632 |
| group6 | 0x05 0x0C | _group6_mio0SegmentRom, _group6_geoSegmentRom + Start, End | 90296 | 57616 | 912 |
| group7 | 0x05 0x0C | _group7_mio0SegmentRom, _group7_geoSegmentRom + Start, End | 53552 | 20592 | 880 |
| group8 | 0x05 0x0C | _group8_mio0SegmentRom, _group8_geoSegmentRom + Start, End | 13512 | 4480 | 144 |
| group9 | 0x05 0x0C | _group9_mio0SegmentRom, _group9_geoSegmentRom + Start, End | 65912 | 26976 | 688 |
| group10 | 0x05 0x0C | _group10_mio0SegmentRom, _group10_geoSegmentRom + Start, End | 147968 | 77008 | 1648 |
| group11 | 0x05 0x0C | _group11_mio0SegmentRom, _group11_geoSegmentRom + Start, End | 93888 | 29680 | 1184 |
| group12 | 0x06 0x0D | _group12_mio0SegmentRom, _group12_geoSegmentRom + Start, End | 405264 | 199728 | 3152 |
| group13 | 0x06 0x0D | _group13_mio0SegmentRom, _group13_geoSegmentRom + Start, End | 96608 | 41200 | 1152 |
| group14 | 0x06 0x0D | _group14_mio0SegmentRom, _group14_geoSegmentRom + Start, End | 151944 | 80480 | 1664 |
| group15 | 0x06 0x0D | _group15_mio0SegmentRom, _group15_geoSegmentRom + Start, End | 97912 | 51424 | 1536 |
| group16 | 0x06 0x0D | _group16_mio0SegmentRom, _group16_geoSegmentRom + Start, End | 24184 | 11168 | 336 |
| group17 | 0x06 0x0D | _group17_mio0SegmentRom, _group17_geoSegmentRom + Start, End | 86128 | 40016 | 1744 |

Some names carry an address of another version (`bowser_seg6_anims_06057690` lies at 0x060577E0). Use the symbols, not the numbers in them.

## Cost

Heavy: Bowser 1002 triangles, koopa 360. E1 has up to about 56 shotgun guys in a level (all skills together); if that is too much, chuckya (44) can take the koopa's place. How many of each can be on screen at 30 frames per second has not been measured.

## Checked

- `make_cast.py --check`: every symbol against the map and the program of our own build, every pair has the groups of all its actors and shots, animation numbers exist, sound values equal those in `include/sounds.h`.
- In the real engine: all actors of all pairs at their sizes, all pickups, decorations, shots and effects that belong to the common groups, all eight weapons, both extra key colours and the green flame. Looked at one picture of each.
- All sounds of the table can be heard and end by themselves (measured, not listened to).

## Not checked

- A console, or a second emulator. The start from power-on: the tests begin at the saved state before the loader.
- Animations other than the standing one in the engine; their meaning comes from the source and from own drawings of all their frames.
- The actors spiny_ball, koopa_no_shell, swoop, snow_tree and palm_tree in the engine. Only spiny_ball has a part (the shot of enemy_lakitu).
- Enemy movement, the movement of weapons, the culling cure, the look of anything in a real level.
- Whether the sounds please the ear or fit the event.
