"""Does the right song play in every level, does the change work, what is left of the processor? Memory is written to change levels (test only).

    python tools/songs.py [E1M1,E2M3 | all] [--wav build/songs.wav]
"""
import argparse

import numpy as np

import emu
import levels
import run

PLAYER = 0x80222618  # gSequencePlayers[0], SEQ_PLAYER_LEVEL


def main():
    p = argparse.ArgumentParser()
    p.add_argument("levels", nargs="?", default="all"), p.add_argument("--wav")
    a = p.parse_args()
    names = levels.Wad().levels()
    g = run.Game()
    e, heard = g.e, []

    def report(what, seconds=4):
        g.sound = []
        f, v = g.frames, e.vi
        g.step(int(30 * seconds))
        x = np.concatenate(g.sound).astype(float)
        heard.extend(g.sound)
        g.sound = None
        r = np.sqrt((x ** 2).mean())
        print(f"{what:12} our song {e.u32(g.S['playing']):2}, player on {e.u8(PLAYER) >> 7}, sequence {e.u8(PLAYER + 5):#x}, volume {e.f32(PLAYER + 0x18):.2f}, errors {e.u32(0x80332e50):#x}, rms {r:5.0f}, peak {np.abs(x).max():5.0f}, "
              f"{(e.vi - v) / (g.frames - f):.2f} video frames per game frame", flush=True)

    report("title")
    for n in names if a.levels == "all" else a.levels.split(","):
        g.start(names.index(n))
        report(n, 3)
    g.now([0x1000 << 16] * 3 + [0])
    report("pause")
    g.now([0x1000 << 16] * 3 + [0])
    report("goes on")
    g.write("game", 48, 1)  # exit
    report("tally", 8)
    g.now([0x8000 << 16] * 3 + [0])
    g.step(60)
    report("next level")
    if a.wav:
        run.wav(a.wav, heard)


if __name__ == "__main__":
    main()