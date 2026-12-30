# Design

A first-person shooter that runs inside Super Mario 64 (US), loaded through the controllers with the bug that also runs the Bad Apple movie. Not a port of Doom: **Mario 64's engine, tiles, models, animations, sounds and instruments, and our own rules.** The level layouts are those of Freedoom, or of the player's own `DOOM.WAD`, rebuilt for this engine. Freedoom comes in four input files, one for each episode; a password only works in the file with its world, and in another one the game says which episode it belongs to.

Title: **COIN OPERATED**

## Our own rules
- You are Mario, seen from inside his head. You can run, strafe and **jump**, and landing on an enemy hurts it.
- **Coins are your ammunition and your health.** Shooting costs coins. Picking up coins heals, like in Mario 64. Enemies drop coins.
- You start with four lives in stock, so there are five tries; a mushroom gives one more, but the same mushroom only once. **Losing one starts the world again with the weapons, coins and shield you brought into it**, and at least 100 health and the kit of that world. After the last one the game goes back to the title.
- **The kit** is what you would have found on the way, by the number of the world: from the second on the triple cannon and 100 coins, from the third the gatling, the Bob-omb cannon, 150 coins and 50 shield, from the fifth 200 coins and 100 shield. The fourth episode counts one world further. You get it when you pick a world on the title, after a lost life (never less than you have then), and at the start of the fourth episode: every episode begins anew, without what you had. "Start again" in the pause menu is the same as losing a life: it costs one and gives the kit. Without a life it does not work.
- **A password** of eight letters holds the world, the difficulty, the weapons, coins (in tens), the big purse, health and shield (in twenties) and up to seven lives. The pause page shows the one for the start of this world, the tally the one for the next. The lives of this world's mushrooms are not in the one on the pause page, because the mushrooms will be there again. A check byte refuses typing mistakes: one wrong letter gets through in about 1 of 500 cases. The letters are those that this font shows clearly: no I, O, 0, 1 and no Z, and a % instead. Passwords from the time of eight weapons still work.
- **Every episode has its own ending**, and the weapons stay behind.
- **The weapon that ran out comes back:** when the coins do not pay for a shot, the best weapon that works takes over, until there are coins for some shots of the old one. If the stand-in runs out too, the old one is not forgotten. It does not come back while Z is held, except to bare hands. The Bob-omb and star cannons wait for a second without a shot and then for a new press: nobody wants a bomb at his feet that he did not ask for. Changing by hand ends all that.
- **The red shell** costs 4 coins. It slides along the floor, climbs steps, goes through a whole row of foes and bounces off walls up to six times. Who catches it gets 2 of the 4 coins back, but no health, so that a wall is no spring of health. Only three can be out at once. The eighth foe hit by the same shell gives 10 coins. It opens doors that have to be shot.
- **The throwing gloves** cost nothing. Z lifts a foe of at most 60 health, or a Bob-omb, Z again throws it. He carries it for four seconds at most (a Bob-omb five, then it goes off), then a foe breaks free and bites. While he carries somebody he walks slower, cannot shoot, and has a shield against shots from the front. Who holds Z lifts the next small foe that comes near, but no Bob-omb, and only one for each press. Big ones are too heavy. Changing the weapon puts down whom he carries, and that one cannot be lifted again for two seconds. Nobody is taken along into the next world.
- These two are options, not more power: in 96 staged fights for each weapon, six levels, normal and hard, the red shell cost about as much health as the triple cannon and the gatling, at a price between the two. The gloves cost a little more health than the coin cannon, but less than half of its coins.
- **Where they lie:** the layouts know nothing of them, so the places are ours (`OURS` in `tools/levels.py`), one in each of 16 worlds. Red shell: E1M4, E1M6, E2M4, E2M7, E3M2, E3M7, E4M1, E4M6. Gloves: E1M2, E1M7, E2M2, E2M5, E3M3, E3M5, E4M3, E4M4. They are not part of the kit.
- A secret gives 10 health, also above 100, and 20 coins. Small coins heal even when the purse is full; big packs wait until there is room.
- Slime and lava count the time over them, also in the air: hopping does not help. Beside them the counter falls half as fast. Four pits without a way out (two in E1M3, two in E4M7) have a higher jump, and the rim of one pool in E4M9 cannot be jumped over, because nobody would come out again.
- Things on the tally are only those that can always be taken: bits of heart and shield, mushrooms and power-ups.
- **The first four seconds are quiet:** foes that wake then wait before they attack, and not all for the same time.
- When there are more foes in sight than the console can draw, the far ones are left out. Those nearer than a run of about two seconds and those that aim at somebody are always drawn.
- Foes bite and ram you only where nothing solid is between you. The star cannon's own blasts do not hurt you, Bob-ombs do.
- The enemies are Mario 64's own cast. Every Doom monster type is played by somebody with a similar role.
- Doom's textures become the nearest of Mario 64's own 32x32 / 32x64 / 64x32 tiles. No picture, sound or song of Doom is used as it is. Songs are played by Mario 64's soundfont.
- A map (button L) shows the walls seen so far, the ways out in green. The sign found in some levels shows the rest.
- A face of a switch means a switch: where the layouts only use it as decoration, the wall is bare or carved stone.
- Keys, doors, lifts, switches, secrets, teleporters, damaging floors and exits work like the level layout expects them to. **The jump is the exception, on purpose:** it reaches ledges the layouts never meant to be reached. With it a search program on the PC got to the exit with fewer keys, or none, in six levels (E1M4, E2M7, E3M7, E4M3, E4M4, E4M8). Finding such ways is part of the fun.

## How it runs
1. The fixed start plays the game from power-on to the castle door and starts our loader (1:58).
2. The loader takes in the program and the first world, packed, and unpacks them into the Expansion Pak. They come from a data device in port 2, or from four ordinary controllers ([DEVICE.md](DEVICE.md)).
3. The program starts Mario 64's game loop again, with our own level script. The game's threads, memory pools, object system, geo layouts, collision helpers, text and sound program stay in use.
4. A thread of ours (`src/stream.c`) takes in the other worlds while the game runs, in the order in which they are played, and passes on what the player presses. When everything is there the game reads its controllers itself again.

## Memory (8 MB)
| Address | What |
|---|---|
| 0x80000000 - 0x803FFFFF | the game, as usual |
| 0x80400000 | our code and data, then packed levels and songs. They arrive here from the ports |
| behind them, up to 0x807FFFFF | unpacked level, vertices, display lists |

## Rules for everybody who works on this
- `build/` is never published. It holds things made from the user's WAD and from the game.
- The WAD is read only where it is installed. Never copy it or parts of it anywhere except converted into `build/`.
- Do not copy code from id's source (`external/DOOM`, GPL). It may be read to learn facts about the format.
- The ROM and the decompilation are read only. All paths are in `config.json`.
- What the players' PCs run (`tools/build.py` and what it imports) uses only the standard library of Python. The tests may use numpy.
- Say what was tested and what was not.
