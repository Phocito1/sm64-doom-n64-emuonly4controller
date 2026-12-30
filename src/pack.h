#pragma once
#include "draw.h"

/* What tools/pack.py puts behind the code. */
struct PackedLevel { char name[8]; u32 at, size; u8 cast, sky, bossTag, song; u32 need; }; /* at: from the start of the pack; bossTag: what the end of the boss sets off; need: when the pack is there up to this place, the level and its song are */
struct PackedSong { u32 at, size; };
struct Pack { s32 nTiles, nLevels; u32 songs; s32 nSongs; struct Tile tiles[1]; /* then nLevels of struct PackedLevel */ };
extern const u8 packed[];
#define PACK ((const struct Pack *) packed)
#define SONGS ((const struct PackedSong *) (packed + PACK->songs)) /* 0: the bank of instruments */
enum { SONG_NONE, SONG_OURS, SONG_TALLY, SONG_END };
void songs_load(void);
void song(s32 n); /* 0: fade out */
s32 song_now(void);
void song_quiet(void);
void song_loud(void);
#define LEVELS ((const struct PackedLevel *) &PACK->tiles[PACK->nTiles])
