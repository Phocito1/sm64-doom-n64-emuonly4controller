/* Starts Mario 64's game loop again, with our level script. Same steps as thread5_game_loop, without what is still in place (controllers, save file, sound). */
#include "game.h"
#include "stream.h"

volatile u32 mailbox[9]; /* for the test tools: [8] state of the stream (stream.h), [0] frames of our loop, [1] damaged reads while loading and streaming */

void rom_read(void *dest, u32 rom, u32 size) {
    osInvalDCache(dest, size);
    while (size) {
        u32 n = size > 0x4000 ? 0x4000 : size;
        osPiStartDma(&gDmaIoMesg, OS_MESG_PRI_NORMAL, OS_READ, rom, dest, n, &gDmaMesgQueue);
        osRecvMesg(&gDmaMesgQueue, &gMainReceivedMesg, OS_MESG_BLOCK);
        dest = (u8 *) dest + n;
        rom += n;
        size -= n;
    }
}

/* The glitch and stage 1 have written into data of the game. Everything that never changes comes fresh from the cartridge. */
static void repair(void) {
    rom_read((void *) 0x80246000, 0x1000, 0x8032D560 - 0x80246000);
    rom_read((void *) 0x80335B60, 0x1000 + 0x80335B60 - 0x80246000, 0x8033A580 - 0x80335B60);
    rom_read((void *) 0x8032EEB0, 0x1000 + 0x8032EEB0 - 0x80246000, 0x8032FD00 - 0x8032EEB0); /* the camera's tables: the glitch and stage 1 */
    rom_read((void *) 0x80330550, 0x1000 + 0x80330550 - 0x80246000, 8); /* two words that the pads wrote to before stage 1 */
    rom_read((void *) 0x80332040, 0x1000 + 0x80332040 - 0x80246000, 8);
}

void boot(struct Header *h) {
    extern const LevelScript levelScript[];
    struct LevelCommand *addr = (struct LevelCommand *) levelScript;

    stream_keep(h);
    repair();
    stop_sounds_in_continuous_banks();
    sRenderedFramebuffer = sRenderingFramebuffer = 0;
    gGlobalTimer = 0;
    gCurrDemoInput = NULL;
    alloc_pool();
    setup_game_memory();
    render_init();
    stream_start();
    for (;;) {
        stream_controllers();
        audio_game_loop_tick();
        select_gfx_pool();
        read_controller_inputs();
        addr = level_script_execute(addr);
        display_and_vsync();
        mailbox[0]++;
        mailbox[1] = stream_bad();
        mailbox[8] = stream_state();
    }
}
