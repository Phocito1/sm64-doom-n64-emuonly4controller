"""Both newest weapons by controller input alone: types a password with all ten weapons on the title, kicks a red shell against a wall and catches it, then lifts a foe and throws him.
Nothing is written to memory, it is only read, to know where to walk.

    python tools/tenweapons.py [--power] [--level E1M2] [--name ten] [--record FILE.json]
--power goes the whole way from power-on in exact mode (about 5 minutes), without it a saved state from after the load is the start: quick, but not a proof.
"""
import argparse
import json
import math
import sys

import numpy as np

import bot
import checks
import emu
from checks import A, DOWN, UP, Z

CUP, CDOWN = 8 << 16, 4 << 16


class Play(checks.Check):
    def __init__(self, a):
        self.a = a
        if a.power:
            self.g = g = bot.Game.__new__(bot.Game)
            g.e = e = emu.Emu()
            g.S = json.loads((emu.BUILD / "symbols.json").read_text())
            g.box, g.sound, g.words, g.O = g.S["mailbox"], None, [], bot.offsets()
            while not e.u32(g.box):
                e.frame()
                g.check()
                assert e.vi < 40000
            g.first = e.polls
            print(f"from power-on: our game runs at video frame {e.vi} ({e.vi / emu.RATE:.2f} s), damaged reads {e.u32(g.box + 4)}", flush=True)
        else:
            self.g = bot.Game()
            print("SHORTCUT: begins with a saved state from after the load", flush=True)
        self.names = checks.levels.Wad().levels()
        self.e, self.O, self.S, self.p = self.g.e, self.g.O, self.g.S, self.g.S["player"]

    def press(self, *words):
        for w in words:
            self.g.tick(w)

    def byte(self, *a): raise AssertionError("this test writes nothing")
    set = set_game = put = byte

    def picture(self, name): self.e.shot(emu.BUILD / f"{self.a.name}_{name}.png")

    def choose(self, weapon):
        for _ in range(14):
            if self.get("weapon") == weapon and self.get("nextWeapon") == weapon:
                break
            self.press(CUP, CUP, 0, 0)
            self.press(*[0] * 14)
        self.press(*[0] * 12)
        return self.get("weapon") == weapon


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--power", action="store_true"), p.add_argument("--level", default="E1M2"), p.add_argument("--name", default="ten"), p.add_argument("--record"), p.add_argument("--wait", type=int, default=0, help="so many pictures more on the title")
    a = p.parse_args()
    c = Play(a)
    want = c.names.index(a.level), 1, 4, 150, 100, 0, 0x3FF, 200
    letters = checks.make(c, *want)
    c.press(*[0] * (40 + a.wait))
    c.press(DOWN, DOWN, 0, 0, DOWN, DOWN, 0, 0, A, A, 0, 0)
    for k in letters:
        c.press(*([UP, 0] * k if k <= 16 else [DOWN, 0] * (32 - k)), A, 0)
    c.press(*[0] * 70)
    got = c.game("number"), c.game("skill"), c.game("lives"), c.get("coins"), c.get("health"), c.get("armor"), c.get("owned"), c.get("purse")
    text = "".join(checks.LETTERS[k] for k in letters)
    checks.result(f"password {text} gives all ten weapons", got == want and c.game("state") == 1, f"{got}")

    kinds = len(bot.KINDS)
    shell = kinds + checks.SHOTS.index("T_SHOT_SHELL")
    ok = c.choose(8)
    coins = c.get("coins")
    c.press(Z, Z)
    seen = 0
    for n in range(150):
        c.press(0)
        t = c.mobs()
        seen += any(k == shell and s == bot.SHOT for k, s in zip(t("kind", "u1"), t("state", "u1")))
        if n == 4:
            c.picture("shell")
        if c.get("coins") == coins - 2:
            break
    checks.result("the red shell flies", ok and seen > 3, f"seen for {seen} pictures, coins {coins} -> {c.get('coins')}")

    ok, lifted = c.choose(9), None
    r = bot.Robot(c.g, argparse.Namespace(quiet=True))
    r.begin()
    path = []
    for n in range(2400):
        r.frame += 1
        r.observe()
        if c.held():
            lifted = next(i for i in range(len(r.mobs["kind"])) if c.mob(i) == c.held())
            break
        if r.health <= 0:
            break
        k, m = r.mobs, r.map
        d = np.hypot(k["x"] - r.px, k["y"] - r.py)
        foes = [i for i in np.flatnonzero((k["state"] >= bot.SLEEP) & (k["state"] <= bot.HURT) & (k["health"] > 0) & (k["health"] <= 60)) if bot.KINDS[k["kind"][i]] != "SOUL"]
        if not foes:
            break
        if n % 12 == 0:  # the way to the nearest one, as the robot finds its ways
            r.lineSpecial = r.line_specials()
            f = r.field(r.floor, r.floor, r.ceil)
            start = r.start_cell(f)
            dist, parent = f.search(start, f.tele)
            goal = min((int(c_) for i in foes for c_ in r.item_cells(k["x"][i], k["y"][i], k["z"][i], f)), key=lambda q: dist[q], default=start)
            path = r.way(parent, start, goal)
        near = min(foes, key=lambda i: d[i])
        x, y = k["x"][near], k["y"][near]
        if d[near] > 400 or not f.walkable(r.px, r.py, x, y, 9):
            x, y = r.px, r.py
            for q in path[:60]:
                if f.walkable(r.px, r.py, *m.middle(q), 9) or (x, y) == (r.px, r.py):
                    x, y = m.middle(q)
        off = bot.wrap(math.atan2(y - r.py, x - r.px) / math.pi * 0x8000 - r.yaw) / 0x4C0
        ahead = 80 if d[near] > 140 and abs(off) < 5 else 0
        c.press((int(max(-1, min(1, -off)) * 80) & 255) << 8 | ahead | (Z if d[near] < 180 and abs(off) < 3 and n % 6 == 0 else 0))
    if lifted is not None:
        kind = bot.KINDS[c.e.u8(c.mob(lifted) + c.O["Mob.kind"])]
        c.press(*[0] * 12), c.picture("carried")
        c.press(Z, Z, 0, 0), c.picture("thrown"), c.press(*[0] * 40)
        done = not bot.SLEEP <= c.state(lifted) <= bot.HURT and not c.held()
        checks.result("the gloves lift a foe and throw him", ok and done, f"{kind} lifted after {n} pictures, then state {c.state(lifted)}, health {c.get('health')}")
    else:
        checks.result("the gloves lift a foe and throw him", False, f"nobody lifted, health {c.get('health')}")
    if a.record:
        c.press(*[0] * 60)
        words = c.g.record()
        open(a.record, "w").write(json.dumps(dict(level=a.level, skill=1, payload_sha1=c.e.info["payload_sha1"], result="recorded", end=bot.end_state(c.g), words=[f"{w:08x}" for w in words])))
    print(f"still running at video frame {c.e.vi}, damaged reads {c.e.u32(c.g.box + 4)}")
    sys.exit(not all(checks.OK))


if __name__ == "__main__":
    main()
