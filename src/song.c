/* Our songs in the game's own music program, all played by one bank of the game's instruments. The songs come packed (tools/pack.py), number 0 is the bank. */
#include "pack.h"
#include "audio/data.h"
#include "audio/heap.h"
#include "audio/load.h"
#include "audio/seqplayer.h"

#define SONG 0x19      /* our song takes the place of this song of the game (last Bowser fight), */
#define SONG_BANK 0x1D /* and our bank the place of its bank */
#define SAMPLES 0x11   /* a bank whose samples start where ours are counted from */
#define COMPLETE 2     /* SOUND_LOAD_STATUS_COMPLETE */

/* The game looks here first and then never touches the cartridge */
static void keep(struct SoundMultiPool *pool, u8 *status, void *data, u32 size, s32 id) {
    struct PersistentPool *p = &pool->persistent;
    u32 i;
    for (i = 0; i < 2; i++) {
        if (pool->temporary.entries[i].id == id) {
            pool->temporary.entries[i].id = -1;
        }
    }
    for (i = 0; i < p->numEntries && p->entries[i].id != id; i++) {
    }
    if (i == p->numEntries) {
        p->numEntries++;
    }
    p->entries[i].ptr = data;
    p->entries[i].size = size;
    p->entries[i].id = id;
    status[id] = COMPLETE;
}

/* Call it on the game thread, after set_background_music / sound_reset, and again after each of them: they forget our song. */
static void song_play(u8 *bank, u32 bankSize, u8 *song, u32 songSize) {
    u32 *head = (u32 *) bank; /* instruments, drums, 1 when its places are pointers */
    struct AudioBank *b = (struct AudioBank *) (bank + 16);
    struct SoundAllocPool *pool = &gBankLoadedPool.persistent.pool;

    gAudioLoadLock = AUDIO_LOCK_LOADING; /* the sound thread waits */
    sequence_player_disable(&gSequencePlayers[SEQ_PLAYER_LEVEL]);
    if (!head[2]) {
        patch_audio_bank(b, gAlTbl->seqArray[SAMPLES].offset, head[0], head[1]);
        head[2] = 1;
        osWritebackDCache(bank, bankSize); /* the RSP reads the sample tables */
    }
    gCtlEntries[SONG_BANK].numInstruments = head[0];
    gCtlEntries[SONG_BANK].numDrums = head[1];
    gCtlEntries[SONG_BANK].instruments = b->instruments;
    gCtlEntries[SONG_BANK].drums = b->drums;
    keep(&gBankLoadedPool, gBankLoadStatus, b, bankSize - 16, SONG_BANK);
    keep(&gSeqLoadedPool, gSeqLoadStatus, song, songSize, SONG);
    /* The game refuses instruments that are not inside its pools: let this one reach to the end of the memory, and be full, so that nothing else goes there */
    pool->cur = (u8 *) 0x80800000;
    pool->size = pool->cur - pool->start;
    gAudioLoadLock = AUDIO_LOCK_NOT_LOADING;
    seq_player_unlower_volume(SEQ_PLAYER_LEVEL, 1); /* a message or a jingle may have left it quiet */
    func_80321080(1);
    drop_queued_background_music(); /* nothing of the game may be waiting in front of ours */
    stop_background_music(get_current_background_music());
    play_music(SEQ_PLAYER_LEVEL, SEQUENCE_ARGS(4, SONG), 0);
}

void song_stop(void) { stop_background_music(SONG); } /* fades out in 20 frames */
void song_quiet(void) { seq_player_lower_volume(SEQ_PLAYER_LEVEL, 30, 40); } /* to 40 % within 30 frames */
void song_loud(void) { seq_player_unlower_volume(SEQ_PLAYER_LEVEL, 30); }

#define BANK_ROOM 0x2000
#define SONG_ROOM 0x6000
static u8 *room;
static s32 playing = -1;

s32 song_now(void) { return playing; }

void songs_load(void) {
    const struct Copy { u32 from; u16 to, size; } *c;
    room = arena(BANK_ROOM + SONG_ROOM);
    unpack(packed + SONGS[0].at, room, SONGS[0].size);
    /* what belongs to the game's own sounds is not in the input: it comes from the cartridge */
    for (c = (void *) (room + ((u32 *) room)[3]); c->size; c++) {
        rom_read(arenaNext + 0x80000, c->from, (c->size + 15) & ~15);
        bcopy(arenaNext + 0x80000, room + c->to, c->size);
    }
}

void song(s32 n) {
    if (n == playing) return;
    if (n <= 0 || n >= PACK->nSongs) {
        song_stop();
        playing = -1;
        return;
    }
    gAudioLoadLock = AUDIO_LOCK_LOADING;
    sequence_player_disable(&gSequencePlayers[SEQ_PLAYER_LEVEL]);
    gAudioLoadLock = AUDIO_LOCK_NOT_LOADING;
    unpack(packed + SONGS[n].at, room + BANK_ROOM, SONGS[n].size);
    song_play(room, SONGS[0].size, room + BANK_ROOM, SONGS[n].size);
    playing = n;
}
