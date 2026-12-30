"""All weapons, one after the other, in front of the same foe: pictures, coins spent, damage done. Writes to memory, for tests only.

    python tools/arms.py [LEVEL] [KIND]
"""
import math
import subprocess
import sys

import emu
import levels
import look
import run

NAMES = ["fist", "cannon", "triple", "gatling", "bombs", "fire", "star", "shell", "red shell", "gloves"]
REACH = [120, 400, 300, 400, 420, 400, 450, 120, 400, 120]
MOB, HEALTH, STATE, KIND = 116, 84, 0, 0


def main():
    level, kind = (sys.argv[1:] + ["E1M1", "TROOPER"][len(sys.argv) - 1:])[:2]
    g = run.Game()
    g.start(levels.Wad().levels().index(level), 2)
    _, x, y, angle, _ = [t for t in look.spawns(level) if t[0] == kind and t[4] >> 2 & 1][0]
    files = []
    for w, name in enumerate(NAMES):
        g.start(levels.Wad().levels().index(level), 2)
        d, a = REACH[w], math.radians(angle * 45)
        g.write("player", 0, float(x + math.cos(a) * d)), g.write("player", 4, float(y + math.sin(a) * d))
        P = g.S["player"]
        g.write("player", 64, int((angle * 45 + 180) % 360 / 360 * 65536) << 16 | 100)
        g.write("player", 68, 0 << 16 | 200), g.write("player", 72, 400 << 16 | 0 << 8 | w), g.write("player", 76, w << 24 | 0 << 16 | 0x03FF)
        g.now([0] * 10 + ([0x2000 << 16] * 2 + [0] * 2) * 40)
        done0 = g.e.u32(g.S["game"] + 36)
        for i in range(1, 91):
            g.write("player", 64, g.e.u32(P + 64) & 0xFFFF0000 | 100)
            g.step()
            if i in (8, 14, 24, 60):
                files.append(str(emu.BUILD / f"arm_{name}_{i}.png"))
                g.e.shot(files[-1])
        print(f"{name:8} coins {200} -> {g.e.s16(P + 70)}, foes done {g.e.u32(g.S['game'] + 36) - done0}, weapon now {NAMES[g.e.u8(P + 75)]}", flush=True)
    subprocess.run([sys.executable, str(emu.BUILD.parent / "tools/sheet.py"), str(emu.BUILD / "arms.png"), "8", *files], check=True)


if __name__ == "__main__":
    main()