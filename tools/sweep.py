"""Starts every level on hard and turns round once at up to 12 places. Measures the speed twice: with foes that sleep until they notice him, and with the nearest 60 awake.
For tests: writes to memory (place, direction, health, state of the foes). The player only stands and looks: a real fight can be slower.

    python tools/sweep.py [LEVEL,LEVEL..] [file.state]
"""
import sys
import bot, emu, levels, look, run

names = levels.Wad().levels()
g = run.Game(**({"state": emu.pathlib.Path(sys.argv[2])} if len(sys.argv) > 2 else {}))
which = sys.argv[1].split(",") if len(sys.argv) > 1 else names
O = bot.offsets()
MOBS, USED = g.S["mobs"], g.S["mobsUsed"]
SLEEP, CHASE = bot.SLEEP, bot.CHASE


def wake(x, y, most):
    """the nearest foes hunt, all others sleep"""
    foes = []
    for i in range(g.e.u32(USED)):
        at = MOBS + i * O["Mob"]
        if SLEEP <= g.e.u8(at + O["Mob.state"]) <= bot.HURT:
            foes.append((abs(g.e.f32(at) - x) + abs(g.e.f32(at + 4) - y), at + O["Mob.state"]))
    for k, (_, s) in enumerate(sorted(foes)):
        shift = 8 * (3 - (s & 3))
        g.e.w32(s & ~3, g.e.u32(s & ~3) & ~(0xFF << shift) & 0xFFFFFFFF | (CHASE if k < most else SLEEP) << shift)
    return min(len(foes), most)


for n in which:
    skill = 2
    g.start(names.index(n), skill)
    things = [t for t in look.spawns(n)]
    spots = things[:: max(1, len(things) // 12)][:12]
    for awake in (False, True):
        worst, most, slow, times, woken = 0, [0] * 4, None, [0] * 4, 0
        for k, x, y, a, f in spots:
            g.write("player", 0, float(x)), g.write("player", 4, float(y))
            woken = max(woken, wake(x, y, 60 if awake else 0))
            v0, f0 = g.e.vi, g.frames
            for i in range(24):
                g.write("player", run.YAW, int(i / 24 * 65536) << 16 | 100)
                g.step()
                d = [g.e.u32(g.box + 4 * j) for j in range(2, 6)]
                most = [max(p, q) for p, q in zip(most, d)]
                v = [g.e.u16(g.box + 24 + 2 * j) / 1000 for j in range(4)]
                times = max(times, v, key=sum)
            r = (g.e.vi - v0) / (g.frames - f0)
            if r > worst: worst, slow = r, (k, x, y)
        print(n, f"nearest {woken} awake:" if awake else "foes asleep at first:", f"worst place {worst:.2f} video frames per game frame", slow, "most items, polygon groups, vertices, commands", most, "ms: play, world, objects, drawing", times, flush=True)
