# The two input files, and the device in port 2

The game is one long controller input. There are two forms of it. Both begin at power-on and both are made by `tools/build.py` from a WAD: one input for each episode of Freedoom (these are in the downloads, as `episode-N`), or one with all levels of your own `DOOM.WAD`.

| | `coin-operated.n64replay` | `coin-operated.m64` |
|---|---|---|
| Before the title | four controllers play the start, then a data device in port 2 sends the program and the first world | four controllers play the start and then send the program and the first world |
| During the game | the device goes on sending the other worlds through port 2 | controllers 2 to 4 go on sending the other worlds |
| Player | controller 1 | controller 1 |
| A damaged read | is noticed and asked for again | is noticed, but nobody can ask again: the loader or the stream stops |
| Runs in | our changed ares (sm64-doom-win) | our changed ares (sm64-doom-win) |

**Neither has run on a console.** The device exists only in our emulator. No firmware for it is written, and every speed below comes from the emulator.

**The `.m64` does not work in Mupen64.** The bug at the beginning lets a sound transfer run past the end of the sound chip's memory and wrap around. Mupen64 does not imitate that, so the game goes on as if nothing had happened. The file has the movie format so that known tools can open and convert it.

## What one transfer looks like
The console talks to all controller ports with one 64 byte message. During the game each message does two things: it reads the player's controller in port 1 and it takes 48 bytes from the device in port 2. So the player never waits for the data, and a world that has not come in yet says so on the screen and starts by itself when it is there.

| Port | Sent by the console | Reply | Meaning |
|---|---|---|---|
| 1 | `01` | 4 bytes | buttons and stick, an ordinary controller |
| 2 | `00` or `FF` | 3 bytes | says that it is an ordinary controller |
| 2 | `01` | 4 bytes | buttons and stick, for the start |
| 2 | `27 hi lo` | 1 byte, any value | the next block to send is number `hi lo` |
| 2 | `26` | 51 bytes | the next block. After that the position moves on by one |

Port 1 may not be asked at the same time as `27`. One `26` more than needed is normal, its answer does not matter.

## A block: 51 bytes
| Bytes | Content |
|---|---|
| 0 to 47 | content |
| 48 to 50 | CRC-24 of them (polynomial 864CFB, highest byte first). Its start value is B704CE xor the number of the block, so a good block from a wrong place is noticed as well |

Block 0 is the header (`struct Header` in `start/transfer.h`): `COIN`, size of the first part, where it is loaded to, where it is unpacked to, where it starts, a sum, the mode, then place, size, sum and first block of the second part. The first part begins with block 1, the second part with the block that the header names.

The first part is the program, the sounds' settings, the title song and the first world, packed. The second part is everything else in the order in which it is played.

## With four controllers
The `.m64` uses the four byte reply of an ordinary controller and nothing else, but with values that no hand can make: opposite directions of the cross at once and the stick beyond its rim. It takes four devices that play inputs.

Until the title each controller gives 3 bytes and 6 bits per read, 15 bytes together. The two button bits that do not exist stay 0. In the game controllers 2 to 4 give 11 bytes per read, after one read in which they say `COIN`, `SORT` and `EPAM`.

## The `.n64replay` file, version 2
All numbers have the highest byte first.

| Place | Content |
|---|---|
| 0 | `N64REPLY`, then the version (4 bytes): 2 |
| 12 | SHA-1 of the cartridge, 20 bytes |
| 32 | place, number and CRC-32 of the reads of the four controllers. One read is 4 times 4 bytes |
| 44 | place, number and CRC-32 of the blocks |
| 56 | the reply to `00` (3 bytes), then 5 bytes of 0 |
| 64 | bit time of the device in nanoseconds, its port (2), size of a block (51) |
| 76 to 511 | a small JSON text: `take` is the number of the read from which controller 1 belongs to the player |

An `.m64` made here has the same JSON text in its description field.
