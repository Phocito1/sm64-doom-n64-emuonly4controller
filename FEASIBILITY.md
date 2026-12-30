# Can this be done? What the first look said, and what came out

The question on 2026-12-27: a playable version of all of Doom, directly in Mario 64's engine, loaded with the bug of the Bad Apple movie.

**Answer: yes, as a game of our own.** It has been running since 2026-12-28 (see [README](README.md)), in one emulator.

## The choice
| | A. id's Doom, running on the console next to Mario 64 | B. our own shooter in Mario 64's engine |
|---|---|---|
| Needs memory for | Doom's pictures and sounds, 3 to 6 MB for each episode | only the layouts: the cartridge has tiles, models and sounds |
| Loading | 3.5 to 6.7 minutes per episode, measured sizes at 8 KB per second | the title about 2:05 after power-on, the other levels come in while you play |
| Rights | GPL code, commercial pictures | our code, layouts from the player's WAD |

B was chosen, also because A would only be Doom on one more machine.

## What made it fit
- **Levels:** 36 levels are 700 KB packed (LZMA, about 19 KB each). Only the running one is unpacked.
- **No pictures loaded:** 93 of Mario 64's own tiles stand in for Doom's 392 textures and floors.
- **Expansion Pak:** our code, the packed levels, the unpacked level and all lists for the graphics chip lie in the upper 4 MB. The game itself keeps the lower 4 MB.
- **Speed:** only what can really be seen is drawn. Walls, steps and lintels hide what is behind them, column by column. Three small functions of Mario 64 (two for matrices, one for shadows) are replaced by our own faster ones.

## Measured
All in our changed ares, on game build `e94a62686ea0949954b3a679b6d51880ef8c70d7`, unless a line names an earlier one. "Power-on" lines use controller port input only and write nothing to memory. They run with an Expansion Pak, an empty save chip, our own boot program in place of the console's (equally long in this emulator, and after it the memory is the same but for 8 leftover bytes) and one of the positions of the sound clock where the bug works. All others begin with a saved state just before the loader, and those marked (memory) also write to memory.
- **From power-on, `coin-operated.n64replay`** (SHA-1 `dbf27a921671adc33702188a3bb7b2af495cb163`, four controllers, then a data device in port 2): our game begins at video frame 7380, 123.36 s after power-on, all levels are there at frame 9008 (150.57 s). No damaged transfers. The test's script then presses Start in port 1 and E1M1 runs ([log](logs/poweron_device.txt)). Evidence level L4. The device exists only in our emulator. Its speed is a choice of ours, not a measurement on a console.
- **From power-on, `coin-operated.m64`** (SHA-1 `7b2d7d82afec523cdef1b49db935c8dfe83ec439`, ordinary controller replies on four ports): our game begins at video frame 7835, 130.96 s after power-on, all levels at frame 14,905 (249.14 s), while E1M1 runs. No damaged transfers ([log](logs/poweron_pads.txt)). Evidence level L4.
- **The two newest weapons from power-on, controller input only:** with the `.n64replay`, a password typed on the title gives all ten weapons, then a red shell is kicked, and a foe is lifted and thrown ([log](logs/tenweapons_poweron.txt)). A script that reads the game's memory chose the inputs while it ran, so this is not a finished input file.
- **Playing while the rest comes in** (release 1.0)**:** the robot chose E1M1 on the title of the `.m64` and finished it while controllers 2 to 4 were still sending the other levels (from a saved state of the same play, taken just before the title).
- **Damaged transfers:** three runs in which chosen reads of the device were spoiled on purpose, and one without. In the worst one 2,876 of 20,458 reads were noticed as damaged. The loader and the game asked for the blocks again, and the levels in memory were the same as in the file ([log](logs/faults.txt)).
- **Speed and crashes (memory):** up to 12 places in each of the 36 levels, one turn at each, on hard, the player only looks: no crash ([log](logs/sweep_final.txt)). These are averages over about one second, in the emulator's faster mode.
  - Foes asleep until they notice him: 23 levels keep 30 pictures per second at the worst place, the slowest (E4M3) has 23.6.
  - The nearest 60 foes awake: 15 levels keep 30, the slowest (E4M9) has 18.5.
  - Release 1.0 (input file `0229526d...`) had 22 and 13 levels, slowest 24.3 and 18.2.
  - An earlier build (input file `2bed994b...`) had 25 and 18 levels, slowest 25.2 and 18.9. It compiled Mario 64's drawing code again from the decompilation. Since 1.0 this is not done any more, so that the download has nothing of the game inside.
- **Every level can be finished (memory):** a robot with a health cheat reached the exit of all 36 ([log](logs/levels_cheat_final.txt)).
- **Rules, and bugs that were there once (memory):** `tools/checks.py`, 55 of 55 ok ([log](logs/checks_final.txt)). For nearly all of the first 34 the rule was taken out once in a copy, to see that the check notices. The six for bugs of the two new weapons were run on the build from before those fixes, and all six noticed.
- **Same worlds as 1.0:** the 36 levels and 32 songs made from `DOOM.WAD` are the same, byte for byte, as those that release 1.0 makes. New since then: room for 1200 instead of 700 things in a level, parts of our sound bank that belong to Mario 64 are now copied from the cartridge while the game starts and are no longer in the input file, and other WADs (below).

### With Freedoom
Phase 1 of Freedoom 0.13.0 (`freedoom1.wad`), one input file for each episode, same program. These are the episodes in the download ([log](logs/freedoom.txt)):
- **From power-on, controller port input only:** all four episodes start as `.n64replay` and as `.m64`, and all their levels arrive, with no damaged transfers. Evidence level L4.
- **Every level can be finished (memory),** as far as the robot with the health cheat shows: it reached an exit of 28 of 36 on its own. In six more it had to be put down further along its way one to three times (E1M2, E2M5, E4M5, E4M6, E4M7, E4M9). In E3M3 and E3M7 the way was only tried in pieces. This was done on game build `97426949...`, which lacks only two texts of today's (the password of another episode, the end of a single episode). No person has played them.
- E3M7 has a pit that can only be crossed with the jump button.
- **Speed (memory):** the levels are larger. With the foes asleep 10 of 36 keep 30 pictures per second at the worst place, the slowest (E4M7) has 22.9. With the nearest 60 awake 5 keep 30, the slowest (E1M6) has 17.5.

### Earlier builds with the same rules, not repeated since
- **A whole episode from power-on, controller input only** (first build, input file `e57a129a6609cbb0c84d56238bfaf68bbbbcaf36`): the robot's recording of E1M1 to E1M8 on normal, 31,077 words, no life lost, filmed from power-on to the last tally. The end is exactly as recorded, down to position, health and coins ([log](logs/film_episode1.txt)). Evidence level L4.
- **Without any cheat** (`973442e5...`, [log](logs/robot_rules.txt)): four lives, 300 s for each level. The levels are chosen by writing to memory, then controller input only.
  - One play each on normal: 28 of 36 finished. It lost all lives in E3M8 and ran out of time in seven others.
  - Samples of the hardest ones: 6 of 8 on easy, 2 of 12 on hard.
  - Episodes in order on normal: episode 1 without losing a life. Episodes 2 and 4 ended by the time limit in E2M7 and E4M3, with two and three lives lost, episode 3 in E3M8 with all of them.
- **The new weapons did not change the rest** (`2bed994b...`): with the same random numbers (written to memory) the robot finished 53 and 53 of 72 plays on normal and lost 35 and 35 lives, before and after ([log](logs/robot_tenweapons.txt)). It takes the new weapons but does not fight with them.
- What the balance changes did: 20 to 28 of 36 on normal ([log](logs/robot_balance.txt)). The first build with a longer time limit is in [robot_final.txt](logs/robot_final.txt).

The robot reads the game's memory to decide what to press. One person has played an earlier build (2026-12-28) and found the difficulty right. The two new weapons and this build have not been played by a person yet.

## Still open
- A real console. The bug works at 3 of 15 tested positions of the console's sound clock (measured with the movie, this game was only run at one), and a console needs a device that plays four controllers, then sends the data in port 2 and leaves port 1 to a person.
- A second emulator.
- Saving on the cartridge. A game goes on with a password or from any level on the title screen, but nothing is stored: the start from power-on depends on what is on the cartridge.

The numbers of the first look at variant A are in [logs/measure_wad.txt](logs/measure_wad.txt), made with `scripts/measure_wad.py`.