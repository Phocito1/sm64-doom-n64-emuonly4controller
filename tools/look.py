"""Pictures of things in a level: puts the player in front of the first thing of each kind (writes to memory, for tests only).

    python tools/look.py E1M1 TROOPER,IMP,BARREL [--distance 350] [--wait 20] [--skill 2] [--god] [--fire] [--name look]
"""
import argparse
import math
import re
import struct
import subprocess
import sys

import emu
import levels
import pack
import run


def spawns(level):
    names = [n for n, _ in re.findall(r"^\s*THING\((\w+),([^,)]*)", (levels.SRC / "things.h").read_text(), re.M)]
    d, _ = levels.convert(levels.Wad(), level, pack.Set())
    n, at = struct.unpack(">2I", d[8 * 8:8 * 8 + 8])
    return [(names[k], x, y, a, f) for x, y, k, a, f, _ in struct.iter_unpack(">hhBBBB", d[at:at + 8 * n])]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("level"), p.add_argument("kinds"), p.add_argument("--distance", type=float, default=350), p.add_argument("--wait", type=int, default=20), p.add_argument("--skill", type=int, default=2)
    p.add_argument("--god", action="store_true"), p.add_argument("--fire", action="store_true"), p.add_argument("--name", default="look"), p.add_argument("--columns", type=int, default=3), p.add_argument("--shots", type=int, default=1), p.add_argument("--weapon", type=int, default=-1)
    a = p.parse_args()
    g = run.Game()
    names = g.e.info["levels"]
    g.start(names.index(a.level), a.skill)
    things, files = spawns(a.level), []
    for kind in a.kinds.split(","):
        kind, _, which = kind.partition(":")
        found = [t for t in things if t[0] == kind and (t[4] >> a.skill & 1)]
        if not found:
            print("no", kind)
            continue
        _, x, y, angle, _ = found[int(which or 0) % len(found)]
        angle *= 45
        px, py = x + math.cos(math.radians(angle)) * a.distance, y + math.sin(math.radians(angle)) * a.distance
        g.write("player", 0, float(px)), g.write("player", 4, float(py)), g.write("player", 8, 0.0), g.write("player", 12, 0.0), g.write("player", 16, 0.0), g.write("player", 20, 0.0)
        g.write("player", run.YAW, int((angle + 180) % 360 / 360 * 65536) << 16 | 100)
        if a.weapon >= 0:
            g.write("player", run.YAW + 4, 0 << 16 | 200)
        g.now([0] * 4 + [0x2000 << 16 if a.fire else 0] * 2000)
        for k in range(a.shots):
            for _ in range(a.wait):
                if a.god:
                    g.write("player", run.YAW, g.e.u32(g.S["player"] + run.YAW) & 0xFFFF0000 | 100)
                g.step()
            files.append(str(emu.BUILD / f"{a.name}_{kind}{which}_{k}.png"))
            g.e.shot(files[-1])
    subprocess.run([sys.executable, str(emu.BUILD.parent / "tools/sheet.py"), str(emu.BUILD / f"{a.name}.png"), str(a.columns), *files], check=True)


if __name__ == "__main__":
    main()
