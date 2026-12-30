"""Where does the processor time go? Runs a few frames instruction by instruction and adds up the time per function of our code (time in the game's own functions counts for our caller).

    python tools/where.py LEVEL x,y,angle [--frames 2] [--lines draw.c] [--file FILE]
"""
import argparse
import bisect
import collections
import ctypes as C
import re
import subprocess

import compile as build
import emu
import levels
import run


def main():
    p = argparse.ArgumentParser()
    p.add_argument("level"), p.add_argument("at"), p.add_argument("--frames", type=int, default=2), p.add_argument("--top", type=int, default=28), p.add_argument("--hot", type=int, default=0), p.add_argument("--lines"), p.add_argument("--file", default=str(emu.FILE))
    a = p.parse_args()
    g = run.Game(a.file)
    g.start(levels.Wad().levels().index(a.level), 2)
    if a.at != "-":
        x, y, angle = map(float, a.at.split(","))
        g.write("player", 0, x), g.write("player", 4, y), g.write("player", run.YAW, int(angle / 360 * 65536) << 16 | 100)
    g.step(6)
    d, e = g.e.d, g.e
    names = sorted((int(m[1], 16) & 0xFFFFFFFF, m[2]) for line in build.tool("nm", emu.BUILD / "obj/game.elf").splitlines() for m in [re.match(r"([0-9a-f]+) [tT] (\S+)$", line)] if m and int(m[1], 16) & 0xFFFFFFFF >= 0x80400000)
    starts = [n[0] for n in names]
    end = g.S["packed"]
    d.n64_rob_time.restype = C.c_uint64
    d.n64_recompiler(0, 1)  # the processor step by step; the other chip cannot be switched while running
    time, count = collections.Counter(), collections.Counter()
    last = [0, 0]
    clock = d.n64_rob_time

    def hook(pc):
        t = clock()
        time[last[0]] += t - last[1]
        count[pc] += 1
        last[0], last[1] = pc, t

    keep = C.CFUNCTYPE(None, C.c_uint32)(hook)
    for at in range(0x80400010, min(end, 0x80430000), 4):
        d.n64_break(C.c_uint32(at), 1)
    d.n64_on_cpu(keep)
    v, f = e.vi, g.frames
    last[1] = clock()
    c0 = e.u32(g.box)
    t0 = clock()
    g.step(a.frames)
    total = clock() - t0
    d.n64_on_cpu(None)
    ms = (e.vi - v) / emu.RATE * 1000 / total  # clock -> ms
    by = collections.Counter()
    n = collections.Counter()
    for pc, t in time.items():
        if pc:
            by[names[bisect.bisect(starts, pc) - 1][1]] += t
    for pc, k in count.items():
        n[names[bisect.bisect(starts, pc) - 1][1]] += k
    print(f"{g.frames - f} game frames, {e.vi - v} video frames; per game frame:")
    for name, t in by.most_common(a.top):
        print(f"{t * ms / a.frames:7.2f} ms {n[name] // a.frames:7} instructions {t * ms / a.frames * 93750 / max(1, n[name] / a.frames):5.1f} cycles each  {name}")
    if a.lines:
        pcs = [pc for pc in count if pc]
        out = subprocess.run([str(build.BIN / "mips64-elf-addr2line"), "-e", str(emu.BUILD / "obj/game.elf")], input="\n".join(map(hex, pcs)), capture_output=True, text=True).stdout.split("\n")
        t2, n2, text = collections.Counter(), collections.Counter(), (build.ROOT / "src" / a.lines).read_text().split("\n")
        for pc, line in zip(pcs, out):
            m = re.search(re.escape(a.lines) + r":(\d+)", line)
            if m:
                t2[int(m[1])] += time[pc]
                n2[int(m[1])] += count[pc]
        for k, t in sorted(t2.most_common(a.top * 2)):
            print(f"{t * ms / a.frames:6.2f} ms {n2[k] // a.frames:6} {k:4} {text[k - 1][:150]}")
    if a.hot:
        text = {int(m[1], 16) & 0xFFFFFFFF: m[2] for line in build.tool("objdump", "-d", emu.BUILD / "obj/game.elf").splitlines() for m in [re.match(r"\s*([0-9a-f]+):\t[0-9a-f]+ \t(.*)", line)] if m}
        for pc, t in time.most_common(a.hot):
            if pc:
                print(f"{t * ms / a.frames:7.3f} ms {count[pc] // a.frames:6} times {pc:#x} {names[bisect.bisect(starts, pc) - 1][1]:22} {text.get(pc)}")


if __name__ == "__main__":
    main()