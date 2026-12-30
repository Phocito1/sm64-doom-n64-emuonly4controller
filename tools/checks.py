"""Checks of rules and of bugs that were there once. Starts from the saved state before the loader and writes to memory (level, position, health): for tests only.

    python tools/checks.py [NAME ..]     all, or only these groups, side by side
"""
import json
import math
import os
import re
import subprocess
import sys

import numpy as np

import config
import bot
import emu
import levels

A, B, Z, START = bot.A << 16, bot.B << 16, 0x2000 << 16, 0x1000 << 16
UP, DOWN, RIGHT = 80, -80 & 255, 80 << 8
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXY%23456789"
HALL = -1384.0, -480.0  # a free place in the first hall of E1M1
SHOTS = re.findall(r"\bT_(?:SHOT|FOE|FX)_\w+", re.search(r"enum Kind \{(.*?)\};", (bot.SRC / "play.h").read_text(), re.S)[1])  # they follow the things of things.h
OK = []


def result(name, good, text):
    OK.append(bool(good))
    print(("ok    " if good else "WRONG ") + name + ": " + text, flush=True)


class Check:
    def __init__(self):
        self.g, self.names = bot.Game(), levels.Wad().levels()
        self.e, self.O, self.S = self.g.e, self.g.O, self.g.S
        self.p = self.S["player"]

    def level(self, name, skill=1):
        self.g.start(self.names.index(name), skill)
        self.g.now([0] * 4000)
        self.m = bot.Map(self.g)

    def words(self, *w): self.g.now(list(w) + [0] * 4000)

    # memory
    def byte(self, at, v):
        shift = 8 * (3 - (at & 3))
        self.e.w32(at & ~3, self.e.u32(at & ~3) & ~(0xFF << shift) & 0xFFFFFFFF | v << shift)

    def set(self, **fields):
        for f, v in fields.items():
            at = self.p + self.O["Player." + f]
            self.byte(at, v) if f in ("weapon", "nextWeapon", "before") else self.g.poke16(at, v)

    def get(self, f):
        at = self.p + self.O["Player." + f]
        return self.e.u8(at) if f in ("weapon", "nextWeapon", "before") else self.e.s16(at)

    def game(self, f): return self.e.u32(self.S["game"] + self.O["Game." + f])
    def set_game(self, f, v): self.e.w32(self.S["game"] + self.O["Game." + f], v)
    def sector(self, i, field): return self.e.f32(self.m.sectorsAt + i * self.O["Sector"] + self.O["Sector." + field])
    def specials(self): return self.g.table(self.m.sectorsAt, self.m.nSectors, "Sector")("special", "u1")
    def mobs(self): return self.g.table(self.S["mobs"], self.e.u32(self.S["mobsUsed"]), "Mob")
    def mob(self, i): return self.S["mobs"] + i * self.O["Mob"]

    # places
    def put(self, x, y, angle=0.0, health=199, coins=200):
        """the player to x, y on the floor there, angle in radians"""
        z = self.sector(int(self.m.sector_at([x], [y])[0]), "floor")
        for f, v in (("x", x), ("y", y), ("z", z), ("vx", 0.0), ("vy", 0.0), ("vz", 0.0)):
            self.e.wf32(self.p + self.O["Player.body"] + self.O["Body." + f], float(v))
        self.set(yaw=int(angle / math.pi * 0x8000), health=health, coins=coins)

    def at(self): return self.e.f32(self.p), self.e.f32(self.p + 4)
    def height(self): return self.e.f32(self.p + self.O["Player.body"] + self.O["Body.z"])

    def middle(self, sector):
        """the place inside this sector that is farthest from its lines. The area outside the map counts as some sector too, so only what lies between its lines"""
        m, i = self.m, np.array(self.m.linesOf[sector])
        x, y = np.concatenate([m.x[i], m.x[i] + m.dx[i]]), np.concatenate([m.y[i], m.y[i] + m.dy[i]])
        c = np.flatnonzero((m.sector == sector) & (m.cx > x.min()) & (m.cx < x.max()) & (m.cy > y.min()) & (m.cy < y.max()))
        px, py = m.cx[c][:, None] - m.x[i], m.cy[c][:, None] - m.y[i]
        t = np.clip((px * m.dx[i] + py * m.dy[i]) / m.length[i] ** 2, 0, 1)
        k = c[np.hypot(px - t * m.dx[i], py - t * m.dy[i]).min(1).argmax()]
        return float(m.cx[k]), float(m.cy[k])

    def peace(self):
        """no foes any more"""
        for i, s in enumerate(self.mobs()("state", "u1")):
            if bot.SLEEP <= s <= bot.HURT:
                self.byte(self.mob(i) + self.O["Mob.state"], 0)

    def arm(self, weapon): self.set(owned=0x3FF, weapon=weapon, nextWeapon=weapon, before=0)

    def hall(self, weapon, *kinds):
        """into the first hall of E1M1, looking north, without foes except the first ones of these kinds. -> their numbers"""
        self.level("E1M1"), self.g.step(30)
        t, ids = self.mobs(), []
        for k in kinds:
            ids.append(next(i for i, (a, s) in enumerate(zip(t("kind", "u1"), t("state", "u1"))) if bot.KINDS[a] in k.split("|") and i not in ids and (bot.SLEEP <= s <= bot.HURT or s == bot.SCENE)))
        for i, s in enumerate(t("state", "u1")):
            if bot.SLEEP <= s <= bot.HURT and i not in ids:
                self.byte(self.mob(i) + self.O["Mob.state"], 0)
        self.arm(weapon), self.put(*HALL, math.pi / 2, 100, 150), self.words(), self.g.step(3)
        return ids

    def bring(self, i, ahead, side=0):
        for f, v in (("x", HALL[0] + side), ("y", HALL[1] + ahead), ("z", self.height())):
            self.e.wf32(self.mob(i) + self.O["Mob.body"] + self.O["Body." + f], float(v))

    def state(self, i): return self.e.u8(self.mob(i) + self.O["Mob.state"])
    def held(self): return self.e.u32(self.p + self.O["Player.held"])

    def before_line(self, i, away, side=1):
        """x, y, angle: so far in front of the middle of line i, looking at it. side -1: behind it"""
        m = self.m
        n = math.hypot(m.dx[i], m.dy[i]) * side
        nx, ny = m.dy[i] / n, -m.dx[i] / n
        return m.x[i] + m.dx[i] / 2 + nx * away, m.y[i] + m.dy[i] / 2 + ny * away, math.atan2(-ny, -nx)

    # what happens in a game
    def through_the_exit(self):
        self.set_game("exit", 1), self.set_game("stateTime", 0)
        self.words(), self.g.step(140)
        self.words(A, A), self.g.step(80)

    def lose_a_life(self):
        self.set(health=0, dead=1)
        self.words(), self.g.step(100)
        self.words(A, A), self.g.step(80)

    def type(self, letters):
        """on the title, as a person does it: up or down to the letter, A for the next"""
        for i in range(8):
            self.byte(self.S["game"] + self.O["Game.typed"] + i, 0)
        self.set_game("menu", 0)
        self.words(0, 0, DOWN, DOWN, 0, 0, DOWN, DOWN, 0, 0, A, A, 0, 0), self.g.step(16)
        typed = []
        for k in letters:
            typed += [UP, 0] * k if k <= 16 else [DOWN, 0] * (32 - k)
            typed += [A, 0]
        self.words(*typed), self.g.step(len(typed) + 70)

    def shown_password(self):
        """the letters that are on the screen"""
        return [self.e.u8(self.S["passwordShown"] + i) for i in range(8)]

    def again_from_the_pause(self):
        self.words(0, START, 0, 0, DOWN, DOWN, 0, 0, A, 0), self.g.step(100)

    def take(self, kind):
        """makes a thing of the level into this kind and puts the player on it. -> True if he took it"""
        t = self.mobs()
        i = next(i for i, s in enumerate(t("state", "u1")) if s == bot.ITEM and i not in self.used)
        self.used.add(i)
        self.byte(self.mob(i) + self.O["Mob.kind"], bot.KIND[kind])
        self.put(self.e.f32(self.mob(i)), self.e.f32(self.mob(i) + 4), 0, self.get("health"), self.get("coins"))
        self.g.step(3)
        return self.e.u8(self.mob(i) + self.O["Mob.state"]) != bot.ITEM


def i_side(line, size): return line * size + 24  # Line.side[0]: behind five floats and two shorts


def door(c):
    for weapon, name in ((1, "shot"), (8, "shot, with a red shell")):
        c.level("E1M2"), c.arm(weapon)
        c.put(*c.before_line(572, 150))
        before = c.sector(188, "ceil"), c.sector(188, "floor")
        c.words(0, 0, 0, *[Z] * 200), c.g.step(60)
        after = c.sector(188, "ceil"), c.sector(188, "floor")
        result(f"E1M2 door that has to be {name}", before != after, f"ceiling and floor of sector 188: {before} -> {after}")


def corner(c):
    c.level("E3M7")
    c.put(5360, -3224)
    x, y = c.at()
    far = 0
    for i in range(16):
        c.put(5360, -3224, i * math.pi / 8 - math.pi)
        c.words(*[UP] * 60), c.g.step(30)
        x1, y1 = c.at()
        far = max(far, math.hypot(x1 - x, y1 - y))
    result("E3M7 narrow corner", far > 200, f"16 directions, the farthest walk was {far:.0f} units")


def faces(c):
    c.level("E4M7")
    at, size, sides, mats = c.S["level"], c.O["Line"], c.e.u32(c.S["level"] + 4), c.e.u32(c.S["level"] + 24)  # struct Level, Side and Material in src/level.h
    special = lambda i: c.e.u8(c.m.at + i * size + c.O["Line.special"])
    got = []
    for line in (898, 914):
        c.level("E4M7"), c.peace()
        mat = c.e.u8(sides + 8 * c.e.u16(c.m.at + i_side(line, size)) + 4)
        shown = c.e.u8(mats + 8 * mat + 6) != mat  # a switch has a second picture for "pressed"
        c.put(*c.before_line(line, 60)), c.words(0, 0, B, B, 0), c.g.step(10)
        got.append((line, shown, special(915)))
    result("E4M7 a switch behind another line looks like one", got == [(898, True, 0), (914, True, 0)], f"line in front, has a switch's face, special of line 915 after B: {got}")


def king(c):
    c.level("E2M8")
    at = c.mob([int(k) for k in c.mobs()("kind", "u1")].index(bot.KIND["BOSS_KING"]))
    c.put(c.e.f32(at) - 500, c.e.f32(at + 4))
    c.g.poke16(at + c.O["Mob.health"], 1)
    c.words(*[Z] * 400)
    dying = out = None
    for n in range(300):
        c.set(health=199)
        c.g.step()
        if dying is None and c.e.u8(at + c.O["Mob.state"]) == bot.DYING:
            dying = n
        if c.game("exit"):
            out = n
            break
    result("E2M8 the king falls to the end", dying is not None and out is not None and out - dying >= 85, f"dying from frame {dying}, exit at {out}")


def life(c):
    c.level("E1M3")
    c.set(coins=170, health=1, owned=0x3FF)  # more coins than the kit of E1M4 has
    lives = c.game("lives")
    c.through_the_exit()  # so that he brings all this into the next level
    came = c.game("number"), c.get("coins"), c.get("owned")
    c.set(coins=0), c.lose_a_life()
    back = c.game("number"), c.get("coins"), c.get("owned")
    result("a lost life gives back what he came with", back == came and c.game("lives") == lives - 1 and c.get("health") == 100, f"level, coins, weapons {came} -> {back}, lives {lives} -> {c.game('lives')}, health {c.get('health')}")


def kit(c):
    def comes():
        """into E1M4 through the exit of E1M3, with the first cannon and 7 coins"""
        c.level("E1M3")
        c.set(coins=7, owned=3), c.through_the_exit()
        return c.get("coins"), c.get("owned"), c.game("lives")
    came = comes()
    c.lose_a_life()
    dead = c.get("coins"), c.get("owned"), c.game("lives")
    comes(), c.again_from_the_pause()
    again = c.get("coins"), c.get("owned"), c.game("lives")
    result("a lost life and a new start from the pause give the kit", came == (7, 3, 4) and dead == again == (150, 31, 3), f"coins, weapons, lives: came with {came}, after a lost life {dead}, started again {again}")
    c.set(coins=9), c.set_game("lives", 0), c.again_from_the_pause()
    result("no new start without a life", c.game("paused") == 1 and c.game("lives") == 0 and c.get("coins") == 9, f"paused {c.game('paused')}, lives {c.game('lives')}, coins {c.get('coins')}")


def end_room(c):
    for what, health, armor, words in (("standing", 100, 0, [0]), ("with much health and shield", 199, 200, [0]), ("hopping all the time", 100, 0, [A, 0]), ("a foe next to him, 5 health left", 5, 0, [0])):
        c.level("E1M8")
        x, y = c.middle([int(s) for s in c.specials()].index(11))
        c.put(x, y, 0, health), c.set(armor=armor)
        if health == 5:
            at = c.mob([int(q) for q in c.mobs()("kind", "u1")].index(bot.KIND["BRUTE"]))
            for f, v in (("x", x - 150), ("y", y), ("z", c.height())):
                c.e.wf32(at + c.O["Mob.body"] + c.O["Body." + f], v)
            c.byte(at + c.O["Mob.state"], bot.CHASE)
        c.g.now(words * 600)
        for n in range(1, 400):
            c.g.step()
            if c.game("exit") or c.get("dead"):
                break
        good = c.game("exit") == 1 and not c.get("dead") and (n < 145 if health == 5 else 145 < n < 160)
        result(f"E1M8 end room, {what}", good, f"{'exit' if c.game('exit') else 'NO EXIT'} after {n / 30:.1f} s, health {c.get('health')}")


def slime(c):
    c.level("E1M3"), c.peace()
    special = [int(s) for s in c.specials()]
    x, y = c.middle(max((s for s in range(c.m.nSectors) if special[s] == 7), key=lambda s: (c.m.sector == s).sum()))
    lost = []
    for words in ([0], [A, 0]):
        c.put(x, y, 0, 200), c.set(burn=0, armor=0)
        c.g.now(words * 400), c.g.step(300)
        lost.append(200 - c.get("health"))
    result("hopping does not save him from slime", lost[0] == lost[1] == 30, f"10 seconds cost {lost[0]} health standing, {lost[1]} hopping")


def pits(c):
    for name, line, sector in (("E1M3", 687, 39), ("E1M3", 685, 46), ("E4M7", 577, 172), ("E4M7", 583, 174)):
        c.level(name), c.peace()
        c.put(*c.before_line(line, 60, 1 if c.m.s0[line] == sector else -1))
        low = c.height()
        c.words(UP, UP, A | UP, *[UP] * 60), c.g.step(45)
        where = int(c.m.sector_at(*[[v] for v in c.at()])[0])
        result(f"{name} out of the pit, sector {sector}", c.height() > low + 150 and c.e.u8(c.p + c.O["Player.body"] + c.O["Body.ground"]), f"height {low:.0f} -> {c.height():.0f}, now in sector {where}")


def pool(c):
    c.level("E4M9")
    c.put(*c.before_line(1229, 70, 1 if c.sector(int(c.m.s0[1229]), "floor") > c.sector(int(c.m.s1[1229]), "floor") else -1))
    high = c.height()
    c.words(UP, UP, A | UP, *[UP] * 60), c.g.step(60)
    result("E4M9 no jump into the pool without a way out", c.height() >= high, f"height {high:.0f} -> {c.height():.0f}")


def coins(c):
    c.level("E1M3")
    c.used, got = set(), []
    for kind, health in (("COIN", 50), ("COINS60", 50), ("COIN", 100)):
        c.set(coins=200, health=health)
        got.append((c.take(kind), c.get("health")))
    result("coins heal when the purse is full", got[0][0] and got[0][1] > 50 and got[1] == (False, 50) and not got[2][0], f"a coin at 50 health: taken, health {got[0]}; a pack of 60: {got[1]}; a coin at 100 health: {got[2]}")
    c.level("E1M3")
    c.used = set()
    c.set(coins=4, owned=15, weapon=3, nextWeapon=3)
    c.words(*[Z] * 40), c.g.step(60)
    empty = c.get("weapon")
    c.take("COINS10"), c.g.step(20)
    result("back to the weapon that ran out", empty == 0 and c.get("weapon") == 3, f"gatling with 4 coins: weapon {empty}, with {c.get('coins')} coins again: weapon {c.get('weapon')}")


def weapons(c):
    c.level("E1M3"), c.peace()
    c.used = set()

    def dry(weapon, coins, owned=0xF, words=(), hold=40):
        """shoots for a while, more than the purse can pay, then other inputs"""
        c.set(coins=coins, owned=owned, weapon=weapon, nextWeapon=weapon, before=0, health=100)
        c.words(*[Z] * hold, *words), c.g.step(hold + 20 + len(words))
        return c.get("weapon")
    empty = dry(3, 3, words=[0, 0x0008 << 16, 0, 0])
    c.set(coins=50), c.words(), c.g.step(20)
    result("a look for another weapon with an empty purse forgets nothing", (empty, c.get("weapon")) == (0, 3), f"gatling empty: weapon {empty}, C-up, then 50 coins: weapon {c.get('weapon')}")
    empty = dry(4, 4, 0x1F, hold=3)
    c.set(coins=60, health=100), c.words(*[Z] * 60), c.g.step(60)
    held = c.get("weapon"), c.get("health")
    c.words(), c.g.step(60)
    result("no bomb goes off by itself", empty == held[0] == 3 and held[1] == 100 and c.get("weapon") == 4, f"Bob-ombs with 4 coins: weapon {empty}; 60 coins, Z held: weapon {held[0]}, health {held[1]}; let go: weapon {c.get('weapon')}")
    got = []
    for weapon, coins, owned, more in ((2, 1, 7, (50,)), (4, 4, 0x1F, (10, 60))):
        got.append([dry(weapon, coins, owned, hold=90)])
        for n in more:
            c.set(coins=n), c.words(), c.g.step(60)
            got[-1].append(c.get("weapon"))
    result("the weapon comes back although its stand-in ran out too", got == [[0, 2], [0, 3, 4]], f"triple cannon with 1 coin, Z held, then 50 coins: weapons {got[0]}; Bob-ombs with 4 coins, then 10, then 60: weapons {got[1]}")
    c.set(coins=60, owned=0x1F, weapon=3, nextWeapon=3, before=4, health=199), c.words(*([Z] * 3 + [0] * 7) * 6), c.g.step(60)
    tapped = c.get("weapon"), c.get("nextWeapon")
    c.words()
    for _ in range(60):
        if c.get("nextWeapon") == 4:
            break
        c.g.step(1)
    had = c.get("coins")
    c.words(*[Z] * 60), c.g.step(60)
    held = c.get("weapon"), had - c.get("coins")
    c.words(0, 0, Z, Z, 0), c.g.step(10)
    result("bombs that came back want a press of their own", (tapped, held, had - c.get("coins")) == ((3, 3), (4, 0), 5), f"Z tapped for 2 s: weapon, next {tapped}; Z held from the change on: weapon, coins spent {held}; pressed again: {had - c.get('coins')} coins")
    c.level("E1M3"), c.peace()
    c.set(coins=60, owned=0x1F, weapon=3, nextWeapon=3, before=4, health=199), c.words(), c.g.step(5)
    came, had = c.get("nextWeapon"), c.get("coins")
    c.set_game("exit", 1), c.set_game("stateTime", 0), c.words(*[Z] * 200), c.g.step(140)
    c.words(A | Z, A | Z, *[Z] * 200), c.g.step(90)
    result("no bomb goes off when Z is held into the next world", (came, c.names[c.game("number")], c.get("weapon"), had - c.get("coins")) == (4, "E1M4", 4, 0), f"weapon {came} came back, Z held through the tally: in {c.names[c.game('number')]} with weapon {c.get('weapon')}, coins spent {had - c.get('coins')}")
    for before, owned, want, name in ((1, 3, 3, "the kit's best weapon is in his hand"), (5, 0x23, 5, "the kit does not hide a better weapon that ran out")):
        c.level("E1M4")
        c.set(coins=0, owned=owned, weapon=0, nextWeapon=0, before=before), c.through_the_exit()
        came = c.get("weapon")
        c.lose_a_life()
        result(name, (came, c.get("weapon")) == (0, want), f"came to E1M5 with weapon {came}, after a lost life: weapon {c.get('weapon')}")


def shell(c):
    ids = c.hall(8, *["TROOPER|GUNNER"] * 4)
    for n, i in enumerate(ids):
        c.bring(i, 400 + 170 * n, n % 2 * 40 - 20)
    c.words(Z, 0), c.g.step(45)
    done = [not bot.SLEEP <= c.state(i) <= bot.HURT for i in ids]
    result("one red shell goes through a whole row", all(done), f"finished {done}, coins 150 -> {c.get('coins')}")
    c.hall(8)
    m, kind, most = c.m, len(bot.KINDS) + SHOTS.index("T_SHOT_SHELL"), 0
    wall = min((i for i in range(m.nLines) if not m.two[i] and m.length[i] > 300), key=lambda i: math.hypot(m.x[i] + m.dx[i] / 2 - HALL[0], m.y[i] + m.dy[i] / 2 - HALL[1]))
    c.put(*c.before_line(wall, 250), 50, 100), c.words(*[Z] * 700)
    for n in range(600):
        c.g.step()
        t = c.mobs()
        most = max(most, int(((t("state", "u1") == bot.SHOT) & (t("kind", "u1") == kind)).sum()))
    result("a red shell makes neither coins nor health", c.get("health") == 50 and c.get("coins") < 100 and 1 <= most <= 3, f"20 s of kicking: health 50 -> {c.get('health')}, coins 100 -> {c.get('coins')}, at most {most} shells at once")


    caught = []
    for far in (60, 150, 250, 350):
        c.hall(8), c.put(*c.before_line(wall, far), 100, 100), c.g.step(2)
        c.words(Z, 0), c.g.step(30)
        caught.append(c.get("coins"))
    result("a red shell comes back from a wall into his hands", caught == [98] * 4, f"100 coins, kicked at a wall 60, 150, 250 and 350 away: {caught}")


def gloves(c):
    a, b = c.hall(9, "IMP", "IMP")
    c.bring(a, 130), c.bring(b, 800, 30), c.g.step(1)
    c.words(Z, 0), c.g.step(12)
    carried = c.held() == c.mob(a), c.state(a) == bot.HELD
    c.words(Z, 0), c.g.step(40)
    result("the gloves lift one and throw him at another", carried == (True, True) and not c.held() and not bot.SLEEP <= c.state(a) <= bot.HURT and not bot.SLEEP <= c.state(b) <= bot.HURT,
           f"in his hands {carried}, then states {c.state(a)} and {c.state(b)}")
    for what in ("weapon", "time", "exit", "life"):
        a, = c.hall(9, "IMP")
        c.bring(a, 130), c.g.step(1)
        c.words(Z, 0), c.g.step(12)
        had, health, lives = c.held() == c.mob(a), c.get("health"), c.game("lives")
        if what == "weapon":
            c.set(nextWeapon=1), c.g.step(2)
            result("another weapon puts down whom he carries", had and not c.held() and c.state(a) == bot.CHASE and c.get("health") == health, f"held before {had}, after {c.held():#x}, state {c.state(a)}, health {health} -> {c.get('health')}")
        elif what == "time":
            c.g.step(112)
            result("who is carried too long breaks free and bites", had and not c.held() and bot.SLEEP <= c.state(a) <= bot.HURT and c.get("health") < health, f"held before {had}, after {c.held():#x}, health {health} -> {c.get('health')}")
        elif what == "exit":
            c.through_the_exit()
            c.words(*[UP] * 20), c.g.step(30)
            result("the next level begins with empty hands", had and not c.held() and c.names[c.game("number")] == "E1M2" and c.get("weapon") == 9, f"held before {had}, in {c.names[c.game('number')]} {c.held():#x}, weapon {c.get('weapon')}")
        else:
            c.lose_a_life()
            c.words(*[UP] * 20), c.g.step(30)
            result("a lost life empties his hands", had and not c.held() and c.game("lives") == lives - 1 and not c.get("dead"), f"held before {had}, after {c.held():#x}, lives {lives} -> {c.game('lives')}")
    a, b = c.hall(9, "BARREL", "IMP")
    c.bring(a, 130), c.bring(b, 1100), c.g.step(1)
    c.words(Z, 0), c.g.step(12)
    had = c.held() == c.mob(a)
    c.words(Z, 0), c.g.step(40)
    result("a Bob-omb can be thrown too", had and not c.held() and c.state(a) not in (bot.SCENE, bot.HELD) and not bot.SLEEP <= c.state(b) <= bot.HURT and c.get("health") == 100, f"held {had}, then states {c.state(a)} and {c.state(b)}, health {c.get('health')}")


    a, = c.hall(9, "IMP")
    c.bring(a, 130), c.g.step(1)
    room = lambda: int(c.m.sector_at(*[[v] for v in c.at()])[0])
    c.words(Z, 0), c.g.step(12)
    was = room()
    c.words(*[UP] * 45), c.g.step(45)
    now, seen, flew = room(), 0, 0
    c.words(Z, 0)
    for _ in range(25):
        c.g.step(1)
        if c.state(a) == bot.THROWN:
            flew += 1
            seen += not c.e.u16(c.e.u32(c.mob(a) + c.O["Mob.obj"]) + 2) & 0x10  # GRAPH_RENDER_INVISIBLE
    result("who is thrown can be seen all the way", now != was and flew == seen > 5, f"lifted in sector {was}, thrown in {now}: drawn in {seen} of {flew} pictures")
    for far in (15, 40):
        a, = c.hall(9, "IMP")
        c.bring(a, 130), c.g.step(1)
        c.words(Z, 0), c.g.step(12)
        had = c.held() == c.mob(a)
        side = 1 if c.sector(int(c.m.s0[89]), "floor") > c.sector(int(c.m.s1[89]), "floor") else -1
        c.put(*c.before_line(89, far, side), 100), c.words(), c.g.step(2)
        high = c.height()
        c.set(nextWeapon=1), c.g.step(20)
        result(f"nobody pushes him over an edge, {far} units before it", had and not c.held() and c.height() == high, f"height {high:.0f} -> {c.height():.0f}")
    a, = c.hall(9, "IMP")
    c.bring(a, 130), c.g.step(1)
    c.words(Z, 0), c.g.step(100)
    had = c.held() == c.mob(a)
    c.set(nextWeapon=1), c.g.step(3), c.set(nextWeapon=9), c.g.step(12), c.bring(a, 130), c.words(Z, 0), c.g.step(6)
    result("a tap on the weapon buttons does not set his time back", had and not c.held(), f"held before {had}, lifted again at once {bool(c.held())}")
    a, = c.hall(9, "BARREL")
    c.words(*[Z] * 400), c.g.step(20), c.bring(a, 130), c.g.step(60)
    bomb = c.held()
    b, = c.hall(9, "IMP")
    c.words(*[Z] * 400), c.g.step(20), c.bring(b, 130)
    lifted = 0
    for _ in range(220):
        was = c.held()
        c.g.step(1)
        lifted += c.held() == c.mob(b) and not was
        c.set(health=100)
    result("who holds Z lifts one small foe, and no Bob-omb", not bomb and lifted == 1, f"Bob-omb lifted: {bool(bomb)}, foe lifted {lifted} times in 7 s")


def places(c):
    """our two weapons lie where tools/levels.py puts them, and can be taken"""
    got = {}
    for name, (_, _, kind) in levels.OURS.items():
        c.level(name)
        want = {levels.RED: "W_RED", levels.GLOVES: "W_GRAB"}[kind]
        t = c.mobs()
        i = next((i for i, (k, s) in enumerate(zip(t("kind", "u1"), t("state", "u1"))) if s == bot.ITEM and bot.KINDS[k] == want), None)
        if i is not None:
            c.put(c.e.f32(c.mob(i)), c.e.f32(c.mob(i) + 4)), c.g.step(3)
        got[name] = i is not None and c.get("owned") >> {"W_RED": 8, "W_GRAB": 9}[want] & 1
    result("both new weapons lie in all their places", all(got.values()) and len(got) == 16, f"{sum(map(bool, got.values()))} of {len(got)} taken" + "".join(f", NOT in {n}" for n, v in got.items() if not v))


def pause(c):
    got = []
    for stick in (DOWN, UP):
        c.level("E1M3"), c.peace()
        lives = c.game("lives")
        c.words(*[stick] * 10, START | stick, stick, stick, A | stick, stick, 0), c.g.step(60)
        got.append((c.game("state"), c.game("paused"), c.game("lives") - lives))
    result("a pause while walking chooses nothing", got == [(1, 0, 0)] * 2, f"state, paused, lives lost after START and A with the stick held back and forward: {got}")


def lap(c):
    """the mushroom, then the password of the pause, typed on the title"""
    c.level("E1M4")
    lives = [c.game("lives")]
    for _ in range(3):
        c.used = set()
        c.take("MUSHROOM")
        lives.append(c.game("lives"))
        c.words(0, START, 0, 0), c.g.step(20)
        letters = c.shown_password()
        c.words(UP, UP, 0, A, 0), c.g.step(60)  # back to the title
        c.type(letters)
        lives.append(c.game("lives"))
    result("the password gives no mushroom twice", lives == [4, 5, 4, 5, 4, 5, 4] and c.names[c.game("number")] == "E1M4", f"lives: at first, after the mushroom, after the password, ..: {lives}")


def poor(c):
    c.level("E1M4")
    c.set(coins=0, owned=0xF, weapon=0, nextWeapon=0, before=3), c.through_the_exit()
    want = c.game("number"), 1, 4, 0, c.get("health"), c.get("armor"), 0xF, 200
    c.set_game("state", 0), c.set_game("menu", 0), c.g.step(5)
    c.type(make(c, *want))
    first = c.get("weapon")
    c.set(coins=70), c.words(), c.g.step(20)
    result("a password without coins: the weapon comes with the coins", (first, c.get("weapon")) == (0, 3), f"at first weapon {first}, with 70 coins weapon {c.get('weapon')}")


def mushroom(c):
    c.level("E1M1")
    lives = [c.game("lives")]
    for _ in range(2):
        c.used = set()
        c.take("MUSHROOM")
        lives.append(c.game("lives"))
        c.lose_a_life()
        lives.append(c.game("lives"))
    result("a mushroom gives its life only once", lives == [4, 5, 4, 4, 3], f"lives: at first, after the mushroom, after dying, after the same mushroom, after dying: {lives}")


def lift(c):
    c.level("E1M3"), c.peace()
    m = c.m
    line = next(i for i in range(m.nLines) if c.e.u8(m.at + i * c.O["Line"] + c.O["Line.special"]) == 62 and m.tag[i] == m.sectorTag[168])
    c.put(*c.before_line(line, 60))
    i = next(i for i, s in enumerate(c.mobs()("state", "u1")) if s == bot.ITEM)
    x, y = c.middle(168)
    z = c.sector(168, "floor")
    for f, v in (("x", x), ("y", y), ("z", z), ("vx", 0.0), ("vy", 0.0), ("vz", 0.0)):
        c.e.wf32(c.mob(i) + c.O["Mob.body"] + c.O["Body." + f], v)
    c.e.w32(c.mob(i) + c.O["Mob.body"] + c.O["Body.sector"], m.sectorsAt + 168 * c.O["Sector"])
    c.byte(c.mob(i) + c.O["Mob.friendly"], 1), c.g.poke16(c.mob(i) + c.O["Mob.time"], 900)  # as if a foe had dropped it
    c.words(0, 0, B, B), c.g.step(45)
    floor, coin = c.sector(168, "floor"), c.e.f32(c.mob(i) + c.O["Mob.body"] + c.O["Body.z"])
    result("a coin goes down with the lift it lies on", floor < z - 50 and abs(coin - floor) < 1, f"floor {z:.0f} -> {floor:.0f}, coin at {coin:.0f}")


def password(c):
    c.level("E2M5", 2)
    c.set(coins=370, health=60, armor=140, owned=0x35F, purse=400)
    c.set_game("exit", 1), c.set_game("stateTime", 0), c.words(), c.g.step(140)
    shown = c.shown_password()  # on the tally
    c.words(A, A), c.g.step(80)  # to E2M6 with all this
    want = c.game("number"), c.game("skill"), c.game("lives"), c.get("coins"), c.get("health"), c.get("armor"), c.get("owned"), c.get("purse")
    letters = make(c, *want)
    c.g.start(0, 0)  # somewhere else
    c.set_game("state", 0), c.set_game("menu", 0), c.set_game("skill", 0), c.set_game("lives", 1)
    c.type(letters)
    got = c.game("number"), c.game("skill"), c.game("lives"), c.get("coins"), c.get("health"), c.get("armor"), c.get("owned"), c.get("purse")
    text = "".join(LETTERS[k] for k in letters)
    result(f"password {text} typed on the title", got == want and c.game("state") == 1 and shown == letters, f"the tally shows {''.join(LETTERS[k] for k in shown)}. Level, difficulty, lives, coins, health, shield, weapons, purse {want} -> {got}")
    for guns in (0x1F, 0xFF):
        before = make_old(c, *want[:6], guns, want[7])
        c.g.start(0, 0), c.set_game("state", 0), c.set_game("menu", 0), c.set_game("skill", 0), c.set_game("lives", 1)
        c.type(before)
        got = c.game("number"), c.game("skill"), c.game("lives"), c.get("coins"), c.get("health"), c.get("armor"), c.get("owned"), c.get("purse")
        result("a password from before still works", got == want[:6] + (guns, want[7]), f"{want[:6]} {guns:#x} -> {got}")
    c.set_game("state", 0), c.set_game("menu", 2), c.set_game("typing", 8)
    for i, k in enumerate(letters):
        c.byte(c.S["game"] + c.O["Game.typed"] + i, k ^ (i == 3))
    c.words(0, 0, START, START), c.g.step(60)
    result("a wrong password is refused", c.game("state") == 0 and c.game("typing") == 8, f"one letter changed: state {c.game('state')}, still typing {c.game('typing')}")


def make(c, number, skill, lives, coins, health, armor, owned, purse):
    """the password as src/password.c describes it, written a second time"""
    name, big, part = c.names[number], purse > 200, lambda v, size: (v + size // 2) // size
    v = 0
    for x, size in (((int(name[1]) - 1) * 9 + int(name[3]) - 1, 36), (skill, 3), (owned >> 2, 256), (part(coins, 10) + 21 * big, 62), (part(armor, 20), 11), (max(part(health, 20), 1) - 1, 10), (min(lives, 7), 8)):
        v = v * size + x
    check = ((v ^ 0x800C0175) * 0x9E3779B1 & 0xFFFFFFFF) >> 24
    v = v ^ (check + 1) * 0x5DEECE6D & 0xFFFFFFFF | check << 32
    return [v >> 5 * i & 31 for i in range(8)]


def make_old(c, number, skill, lives, coins, health, armor, owned, purse):
    """as it was before there were ten weapons"""
    name, big, part = c.names[number], purse > 200, lambda v, size: (v + size // 2) // size
    v = (int(name[1]) - 1) * 9 + int(name[3]) - 1 | skill << 6 | owned >> 2 << 8 | part(coins, 10) << 14 | big << 20 | part(armor, 20) << 21 | max(part(health, 20), 1) << 25 | min(lives, 7) << 29
    check = ((v ^ 0xC0175) * 0x9E3779B1 & 0xFFFFFFFF) >> 24
    v = v ^ (check + 1) * 0x5DEECE6D & 0xFFFFFFFF | check << 32
    return [v >> 5 * i & 31 for i in range(8)]


def episode(c):
    c.level("E1M8")
    c.set(coins=180, owned=0x3FF), c.through_the_exit()
    end = c.game("state"), c.game("number")
    c.words(A, A), c.g.step(80)
    result("episode 1 ends with its own picture, then E2M1 begins anew", end == (3, c.names.index("E1M8")) and c.game("state") == 1 and c.names[c.game("number")] == "E2M1" and (c.get("coins"), c.get("owned")) == (50, 3),
           f"state {end[0]}, then {c.names[c.game('number')]} with {c.get('coins')} coins, weapons {c.get('owned')}")


def apart(c):
    """an input file with one episode only, here the first of Freedoom"""
    text = lambda: c.e.read(c.e.u32(c.S["messageText"]), 40).split(b"\0")[0].decode()
    c.names, all_names = [f"E3M{i}" for i in range(1, 10)], c.names
    letters = make(c, 1, 1, 3, 100, 100, 0, 7, 200)
    c.names = all_names
    c.g.start(2, 1), c.set_game("state", 0), c.set_game("menu", 0)
    c.type(letters)
    result("a password of another episode says which", c.game("state") == 0 and c.game("typing") == 8 and text() == "That world is in episode 3", text())
    letters[3] ^= 1
    c.set_game("menu", 2), c.set_game("typing", 8)
    for i, k in enumerate(letters):
        c.byte(c.S["game"] + c.O["Game.typed"] + i, k)
    c.words(0, 0, START, START), c.g.step(60)
    result("a wrong password is refused there too", c.game("state") == 0 and text() == "No, this is not a password", text())
    c.set_game("typing", 0), c.set_game("menu", 0)
    c.level("E1M8")
    c.through_the_exit()
    end = c.game("state"), c.game("number")
    c.e.shot(emu.BUILD / "apart.png")
    c.words(A, A), c.g.step(80)
    result("an episode without the next one ends, then the title", end == (3, 7) and c.game("state") == 0 and c.game("number") == 0, f"state {end[0]}, then state {c.game('state')}")


GROUPS = [door, corner, faces, king, life, kit, end_room, slime, pits, pool, coins, weapons, shell, gloves, places, mushroom, lift, pause, password, lap, poor, episode, apart]
APART = emu.BUILD / "freedoom/ep1/coin-operated.n64replay"  # tools/build.py --episode 1 makes it


def main():
    want = [g for g in GROUPS if g.__name__ in sys.argv[1:]]
    if len(want) == 1 and (want[0] is not apart or "COIN_EPISODE" in os.environ):
        want[0](Check())
        sys.exit(not all(OK))
    info = json.loads((emu.BUILD / "info.json").read_text())
    if not (emu.BUILD / f"bot_{info['game'][:12]}.state").exists():
        bot.Game()  # makes the state after the load, for all of them
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    other = env | {"COIN_FILE": str(APART), "COIN_EPISODE": "1", "COIN_WAD": str(config.get("freedoom"))}
    want = [g for g in want or GROUPS if g is not apart or APART.exists()]
    running = [subprocess.Popen([sys.executable, __file__, g.__name__], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", env=other if g is apart else env) for g in want]
    lines = []
    for g, r in zip(want, running):
        out, err = r.communicate()
        mine = [x for x in out.splitlines() if x[:6] in ("ok    ", "WRONG ")]
        if r.returncode and not any(x.startswith("WRONG") for x in mine):
            mine.append(f"WRONG {g.__name__} broke: {err.strip().splitlines()[-1:]}")
        print("\n".join(mine), flush=True)
        lines += mine
    good = sum(x.startswith("ok") for x in lines)
    print(f"{good} of {len(lines)} ok")
    sys.exit(good < len(lines))


if __name__ == "__main__":
    main()
