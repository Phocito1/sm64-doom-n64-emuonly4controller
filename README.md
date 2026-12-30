# Coin Operated for the N64 (emulator only, 4 controllers)

> **Emulator only.** It runs in the changed ares v148 that is in the download. No other emulator is known to run it, and it has never run on a real Nintendo 64.
>
> **It needs all four controllers.** The input files play the start on four controllers at once and send the game through the controller ports. The emulator does that part by itself. You play with controller 1.

A first-person shooter that runs inside **Super Mario 64**, on an unmodified US game. Nothing is patched: the whole game comes in through the controller ports, with a bug that lets controller input run as a program.

It uses Mario 64's own engine, models, tiles, animations, sound effects and instruments. The rules, the code and the title song are ours. The layouts of the 36 worlds and their songs come from [Freedoom](https://freedoom.github.io/), a free game by many people, and are rebuilt with Mario's tiles and instruments.

**All you need is your own copy of Super Mario 64, the US version, as a ROM file.** It is not included, here or in the download.

> This repository has the game itself: the code that runs on the N64, and the controller input files that bring it in. **If you just want to play on Windows, take [sm64-doom-win](https://github.com/Phocito1/sm64-doom-win).**

## The input files
`Coin-Operated-1.1-n64.zip` in the releases has the finished input files, one for each episode, in two forms. Both begin at power-on and contain nothing but controller port traffic:

- **`episode-N.n64replay`**: four controllers up to the bug, then a data device in port 2. **Port 2 streams the worlds while you play in port 1**, so there is no long loading: the title is there after about 2:05.
- **`episode-N.m64`**: the same with ordinary controller replies on all four ports, as a Mupen64 movie. Ports 2 to 4 stream while you play in port 1. No hand could press what they send, that takes a machine that plays inputs. The title is there after about 2:15.

[docs/DEVICE.md](docs/DEVICE.md) describes both. The `.m64` does not work in Mupen64 itself, which does not imitate the sound chip closely enough for the bug.

You may pass these files on, if Freedoom's licence and credits (`licenses/Freedoom` in the download) and [CREDITS.md](CREDITS.md) go along.

### With DOOM's own levels
If you own the first DOOM, the download can also make an input file with all its 36 levels from your `DOOM.WAD`: `make-input.bat`. That file has the levels and songs of your WAD inside, so do not pass it on.

To play them, unpack the download and run

```
play.exe "C:\path\Super Mario 64 (US).z64" episodes\episode-1.n64replay
```

## What is in it
- 36 worlds in four episodes, with doors, lifts, switches, keys, secrets, teleporters, crushers, slime and lava, a tally after each one, an ending for each episode and three levels of difficulty
- **Coins are the ammunition**, and picking them up heals a little
- Ten weapons, among them a coin gatling, a Bob-omb cannon, a **red shell** that bounces off walls and can be caught again, and **gloves** that lift a small foe and throw it at the others
- Mario 64's cast as the enemies: Goombas, Koopas, Boos, Chain Chomps, Mr. I, Whomps, Lakitus and more, with King Bob-omb and Bowser as bosses
- You can jump, and landing on a foe hurts it. World 3-7 has a pit that only a jump gets you over
- Wing, metal and vanish caps, hearts, mushrooms and shields
- Passwords of eight letters bring you back another day. Our game writes nothing to the cartridge
- A map, and songs played by Mario 64's own instruments

The rules in detail: [docs/DESIGN.md](docs/DESIGN.md). Who plays whom: [docs/CAST.md](docs/CAST.md).

## How it works
1. **The start** plays Mario 64 with controller input from power-on to a castle door. There a bug in the sound code makes the game run the controller data as a program, and that writes a small loader.
2. **The loader** takes in the program and the first world and starts them in the Expansion Pak.
3. **The game** starts Mario 64's game loop again with a script of its own. All other worlds come in while you play, in the order in which they are played. If you choose one that is not there yet, it says so and starts by itself.

What was measured, how, and what is still open: [FEASIBILITY.md](FEASIBILITY.md).

## Build it
For Windows. You need [the SM64 decompilation](https://github.com/n64decomp/sm64) built for the US version, a MIPS gcc (`mips64-elf`), and Python 3.12 with numpy for the tests. To play or test you also need sm64-doom-win, built, in a folder beside this one. Copy `config.example.json` to `config.json` and write your paths into it.

| Step | Makes |
|---|---|
| `python tools/compile.py` | the game's code and both loaders, `build/program/` |
| `python tools/build.py --wad freedoom1.wad --episode 1 --pads --out build/freedoom/ep1` | the two input files of an episode, the same for 2, 3 and 4 |
| `python tools/build.py --pads` | the two input files with DOOM's levels, from your `DOOM.WAD`. The tests use these |
| `python tools/state.py` | the saved state just before the loader, with which most tests begin |
| `powershell -File start.ps1` | plays the one with DOOM's levels, or another: `-Game build/freedoom/ep1/coin-operated.n64replay` |
| `python tools/release.py` | the download, with checksums and a virus scan |

| Folder | |
|---|---|
| `src/` | the game, C for the N64 |
| `start/` | the fixed start, the loader, and the program that replaces the console's boot chip in the emulator |
| `tools/` | converts levels and songs, builds the files, tests |
| `logs/` | what the tests said |

The tests: `poweron.py` goes the whole way from power-on by controller input only. `checks.py` checks the rules, `sweep.py` visits all worlds and measures the speed, `bot.py` is a robot that plays them, `tenweapons.py` tries the two newest weapons, `film.py` and `trailer.py` make videos. Tests that begin with a saved state or write to memory say so.

## Licence and rights
- Our own code and texts are under the [MIT licence](LICENSE). The tool-assisted input in `start/start_us.json` is by others and keeps [its own](CREDITS.md) (CC BY 2.0). The programs inside the download have their licences in the folder `licenses`.
- Super Mario 64 belongs to Nintendo and DOOM to id Software. Neither has anything to do with this project, and nothing of theirs is in this repository or in the download, only names, sizes and addresses. No code of DOOM is used.
- The start contains **tool-assisted input by others**, from TASVideos publication 3264M. They are named in [CREDITS.md](CREDITS.md). If you show a video of it, please keep that credit.
- Freedoom is by the [Freedoom project](https://freedoom.github.io/) and under its own BSD licence. None of it is in this repository, the download has its levels and songs, its licence and its credits. The project has nothing to do with this one.
- Do not publish what `tools/build.py` makes from `DOOM.WAD`, or saved states. They have parts of the games inside.
