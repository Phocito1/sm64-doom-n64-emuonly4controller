#pragma once
struct Header;
enum { STREAM_RUNS, STREAM_DONE, STREAM_BROKEN };
extern u8 __osContLastCmd;
extern const u8 packed[];
void stream_keep(struct Header *h);
void stream_start(void);
void stream_controllers(void);
s32 stream_ready(u32 end);     /* is everything there up to this place of the pack? */
u32 stream_percent(u32 end);
u8 *stream_end(void);          /* the memory behind the pack */
u32 stream_state(void);
u32 stream_have(void);
u32 stream_bad(void);
