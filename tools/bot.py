"""A robot player. It finishes levels with controller input only: it reads the emulator's memory to know where it is, and never writes to it.

    python tools/bot.py E1M1 [--skill 0..2] [--record file.json] [--shots N] [--god] [--name bot]
    python tools/bot.py E1M1 --on 7 --record file.json        a whole episode in one go
    python tools/bot.py --replay file.json [--shots N]        feeds recorded words blindly and compares the end
    python tools/bot.py all|E1M1,E1M2 --god [--jobs 3]         several levels, logs and pictures in build/<name>/
    python tools/bot.py E1M1 --lives 3 --secret --trace 30     deaths that are allowed, prefers the secret exit, tells every 30 frames what it does
    python tools/bot.py E1M1 --look                            only the plan: what the robot thinks it can reach, no play

It starts from the saved state before the loader (or a copy of that state after the load), a shortcut for tests. The level is chosen in the title's menu with the stick.
--record writes the words of controller 1, one per game frame, from the first frame of our game loop on; replaying them needs no memory access.
--god is a TEST SHORTCUT: it writes health and coins into memory all the time, so that a level can be checked for bugs. Such a run is not a real one.

How it plans: a grid of 24 units over the map with walls made thicker by the player's radius. Every sector has a range of heights that it can have: now, or after a
trigger that can be reached (doors, lifts, switches, keys). The way to the exit is searched with these ranges; where it is still blocked now, the robot first goes to the
trigger or key that opens it.
"""
import argparse
import collections
import json
import math
import pathlib
import re
import struct
import sys
import time

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import compile as build
import emu
import levels
import png
import run

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC, BUILD = ROOT / "src", ROOT / "build"
A, B, Z, START, C_UP, C_DOWN, C_LEFT, C_RIGHT = 0x8000, 0x4000, 0x2000, 0x1000, 8, 4, 2, 1
CELL, RADIUS, HEIGHT, STEP, TOP_SPEED = 24, 46.5, 168, 74, 44
FAR = 1 << 30
FIELDS = {
    "Body": "x y z vx vy vz floor ceil sector wall ground", "Player": "body yaw health armor coins purse keys weapon nextWeapon owned cool swap power dead burn before held",
    "Game": "state number skill time stateTime lives foes secrets items foesDone secretsDone itemsDone exit paused menu leave typing typed", "Sector": "floor ceil special tag heard mover",
    "Line": "x y dx dy length sector flags special tag", "Node": "x y dx dy child", "Sub": "sector", "Spawn": "x y kind angle flags", "Mob": "body yaw health time kind state friendly stage k obj", "Kinds": "health",
    "Mover": "s low high speed time what dir before", "Level": "lines sectors nodes subs spawns nLines nSectors nNodes nSubs nSpawns",
}
FREE, ITEM, SCENE, SLEEP, CHASE, AIM, HURT, DYING, SHOT, FX, HELD, THROWN = range(12)
KINDS = [n for n, _ in re.findall(r"^\s*THING\((\w+),([^,)]*)", (SRC / "things.h").read_text(), re.M)]
KIND = {n: i for i, n in enumerate(KINDS)}
FOES = range(KIND["TROOPER"], KIND["BOSS_BOWSER"] + 1)
BOSSES = {"E1M8": "BRUTE", "E2M8": "BOSS_KING", "E3M8": "BOSS_BOWSER", "E4M6": "BOSS_KING", "E4M8": "BOSS_BOWSER"}


def offsets():
    """where the fields of the game's structs are: the compiler knows"""
    import tempfile
    o = pathlib.Path(tempfile.mkdtemp())
    f = o / "bot_offsets.c"
    mover = re.search(r"struct Mover \{.*?\n\};", (SRC / "world.c").read_text(), re.S)[0]
    names = [(s, m) for s, ms in FIELDS.items() for m in ms.split()]
    text = f'#include "play.h"\n{mover}\n__attribute__((section(".offsets"))) const int offsets[] = {{ ' + ", ".join([f"__builtin_offsetof(struct {s}, {m})" for s, m in names] + [f"sizeof(struct {s})" for s in FIELDS]) + " };\n"
    f.write_text(text)
    build.tool("gcc", *build.FLAGS, "-w", f"-I{SRC}", "-c", f, "-o", o / "bot_offsets.o")
    build.tool("objcopy", "-O", "binary", "-j", ".offsets", o / "bot_offsets.o", o / "bot_offsets.bin")
    v = struct.unpack(f">{len(names) + len(FIELDS)}i", (o / "bot_offsets.bin").read_bytes()[:4 * (len(names) + len(FIELDS))])
    for x in o.iterdir():
        x.unlink()
    o.rmdir()
    out = {f"{s}.{m}": x for (s, m), x in zip(names, v)}
    return {**out, **{s: x for s, x in zip(FIELDS, v[len(names):])}}


class Later(Exception):
    """no way now, but something still moves"""


Special = collections.namedtuple("Special", "how what goal key speed")


def specials():
    """the table of line specials in src/world.c"""
    text = (SRC / "world.c").read_text()
    text = text[text.index("specials[142]"):]
    text = text[:text.index("\n};")]
    out = {}
    for n, row in re.findall(r"\[(\d+)\] = \{ ([^{}]*) \}", text):
        part = [x.strip() for x in row.split(",")] + ["0", "0"]
        key = re.match(r"KEY\((\d)\)", part[2])
        out[int(n)] = Special({x.strip() for x in part[0].split("|")}, part[1], part[2].split("|")[0].strip(), int(key[1]) if key else 0, part[3])
    assert len(out) > 100, "the table in world.c looks different now"
    return out


def wrap(a): return (int(a) + 0x8000 & 0xFFFF) - 0x8000


def unstick(s):
    """the stick position that player.c's stick() turns into s"""
    a = min(abs(s), 1)
    if a < 0.004:
        return 0
    v = (-0.45 + math.sqrt(0.45 * 0.45 + 4 * 0.55 * a)) / 1.1 * 60 + 8
    return int(math.copysign(round(min(v, 68)), s))


class Game(run.Game):
    """run.Game with a recorder; keeps the state after the load, because loading takes a while"""
    def __init__(self):
        e = emu.Emu()
        f = BUILD / f"bot_{e.info['payload_sha1'][:12]}.state"
        if f.exists():
            self.e, self.S, self.box = e, json.loads((BUILD / "symbols.json").read_text()), None
            e.load(f)
            e.fast()
            self.box, self.first, self.sound = self.S["mailbox"], e.polls, None
        else:
            super().__init__(quiet=True)
            self.e.finish_picture(), self.e.save(f)
        self.words, self.O = [], offsets()

    def tick(self, word):
        """one game frame with this word"""
        i = int(self.e.polls - self.e.count)
        while len(self.words) <= i:
            self.words.append(self.words[-1] if self.words else 0)
        self.words[i] = word
        self.e.feed(self.words[:i + 1] + [word] * 400)
        self.step()

    def record(self):
        """the words from the first frame of our loop on"""
        n = int(self.e.polls - self.e.count)
        return (self.words + [self.words[-1]] * (n - len(self.words)))[int(self.first - self.e.count):n]

    def table(self, at, n, name):
        """n structs as a function: field, type -> array"""
        size = self.O[name]
        raw = self.e.read(at, n * size)
        return lambda field, kind, more=0: np.ndarray((n,), kind, raw, self.O[f"{name}.{field}"] + more, (size,))

    def poke16(self, a, v):
        w = self.e.u32(a & ~3)
        self.e.w32(a & ~3, w & 0xFFFF | (v & 0xFFFF) << 16 if not a & 2 else w & 0xFFFF0000 | v & 0xFFFF)


class Map:
    """what never changes in a level, and the grid"""
    def __init__(self, g):
        S, O, e = g.S, g.O, g.e
        n = lambda f: e.u32(S["level"] + O["Level." + f])
        self.g, self.at, self.sectorsAt = g, n("lines"), n("sectors")
        self.nLines, self.nSectors = n("nLines"), n("nSectors")
        t = g.table(self.at, self.nLines, "Line")
        self.x, self.y, self.dx, self.dy, self.length = (t(f, ">f4").astype(np.float64) for f in ("x", "y", "dx", "dy", "length"))
        self.flags, self.tag = t("flags", "u1").copy(), t("tag", "u1").copy()
        self.s0, self.s1 = (t("sector", ">u2", k).astype(np.int64) for k in (0, 2))
        self.two = (self.flags & 4) != 0
        self.s1[~self.two] = self.s0[~self.two]
        self.blocks = ~self.two | (self.flags & 1 != 0)
        t = g.table(self.sectorsAt, self.nSectors, "Sector")
        self.sectorTag = t("tag", "u1").copy()
        t = g.table(n("nodes"), max(n("nNodes"), 1), "Node")
        self.node = [t(f, ">i2").astype(np.float64) for f in ("x", "y", "dx", "dy")] + [t("child", ">u2", k).astype(np.int64) for k in (0, 2)]
        self.nNodes = n("nNodes")
        self.subSector = g.table(n("subs"), n("nSubs"), "Sub")("sector", ">u2").astype(np.int64)
        t = g.table(n("spawns"), n("nSpawns"), "Spawn")
        self.spawns = [(int(k), float(x), float(y), int(a)) for k, x, y, a in zip(t("kind", "u1"), t("x", ">i2"), t("y", ">i2"), t("angle", "u1"))]
        self.near = collections.defaultdict(set)  # neighbours of a sector
        self.linesOf = collections.defaultdict(list)
        for i in range(self.nLines):
            a, b = int(self.s0[i]), int(self.s1[i])
            self.linesOf[a].append(i)
            if self.two[i] and a != b:
                self.linesOf[b].append(i)
                self.near[a].add(b), self.near[b].add(a)
        self.grid()

    def sector_at(self, x, y):
        x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
        at = np.full(x.shape, self.nNodes - 1 if self.nNodes else 0x8000, np.int64)
        nx, ny, dx, dy, c0, c1 = self.node
        while True:
            todo = np.flatnonzero(at < 0x8000)
            if not len(todo):
                return self.subSector[at & 0x7FFF]
            k = at[todo]
            front = (x[todo] - nx[k]) * dy[k] - (y[todo] - ny[k]) * dx[k] > 0
            at[todo] = np.where(front, c0[k], c1[k])

    def cell(self, x, y): return int((y - self.y0) // CELL) * self.w + int((x - self.x0) // CELL)
    def cells(self, x, y): return ((y - self.y0) // CELL).astype(np.int64) * self.w + ((x - self.x0) // CELL).astype(np.int64)
    def middle(self, c): return self.x0 + (c % self.w + 0.5) * CELL, self.y0 + (c // self.w + 0.5) * CELL

    def grid(self):
        x1, y1 = self.x + self.dx, self.y + self.dy
        self.x0, self.y0 = min(self.x.min(), x1.min()) - 5 * CELL, min(self.y.min(), y1.min()) - 5 * CELL
        self.w, self.h = int((max(self.x.max(), x1.max()) - self.x0) / CELL) + 6, int((max(self.y.max(), y1.max()) - self.y0) / CELL) + 6
        self.n = self.w * self.h
        self.dirs = np.array([1, -1, self.w, -self.w, self.w + 1, self.w - 1, 1 - self.w, -1 - self.w])
        self.base = np.array([5, 5, 5, 5, 7, 7, 7, 7])
        c = np.arange(self.n)
        self.cx, self.cy = self.middle(c)
        self.sector = self.sector_at(self.cx, self.cy)
        cells, lines, dists = [], [], []
        reach = 100
        for i in range(self.nLines):
            ax, ay = int((min(self.x[i], x1[i]) - reach - self.x0) / CELL), int((min(self.y[i], y1[i]) - reach - self.y0) / CELL)
            bx, by = int((max(self.x[i], x1[i]) + reach - self.x0) / CELL) + 1, int((max(self.y[i], y1[i]) + reach - self.y0) / CELL) + 1
            ax, ay, bx, by = max(ax, 0), max(ay, 0), min(bx, self.w), min(by, self.h)
            k = (np.arange(ay, by)[:, None] * self.w + np.arange(ax, bx)[None]).ravel()
            px, py = self.cx[k] - self.x[i], self.cy[k] - self.y[i]
            t = np.clip((px * self.dx[i] + py * self.dy[i]) / max(self.length[i] ** 2, 1e-6), 0, 1)
            d = np.hypot(px - self.dx[i] * t, py - self.dy[i] * t)
            m = d < reach
            cells.append(k[m]), dists.append(d[m]), lines.append(np.full(m.sum(), i))
        cells, lines, dists = map(np.concatenate, (cells, lines, dists))
        o = np.argsort(cells, kind="stable")
        cells, lines, dists = cells[o], lines[o], dists[o]
        m = dists < RADIUS
        self.hardCell, self.hardLine = cells[m], lines[m]
        self.hardOf, self.hardAt = np.unique(self.hardCell, return_index=True)
        self.softCell, self.softLine = cells[~m & (dists < 80)], lines[~m & (dists < 80)]
        self.first = np.searchsorted(self.hardCell, np.arange(self.n + 1))

    def crossings(self, i):
        """steps of the grid over line i: cells before, directions, TRUE if it goes from the front to the back"""
        k = self.cells(np.array([self.x[i], self.x[i] + self.dx[i]]), np.array([self.y[i], self.y[i] + self.dy[i]]))
        ax, bx, ay, by = min(k % self.w) - 2, max(k % self.w) + 3, min(k // self.w) - 2, max(k // self.w) + 3
        c = (np.arange(ay, by)[:, None] * self.w + np.arange(ax, bx)[None]).ravel()
        side = lambda c: (self.cx[c] - self.x[i]) * self.dy[i] - (self.cy[c] - self.y[i]) * self.dx[i]
        s0, out = side(c), []
        for j, d in enumerate(self.dirs):
            s1 = side(c + d)
            m = (s0 > 0) != (s1 > 0)
            a, t = c[m], (s0[m] / (s0[m] - s1[m]))
            u = ((self.cx[a] + (self.cx[a + d] - self.cx[a]) * t - self.x[i]) * self.dx[i] + (self.cy[a] + (self.cy[a + d] - self.cy[a]) * t - self.y[i]) * self.dy[i]) / self.length[i] ** 2
            ok = (u > 0) & (u < 1)
            out.append((a[ok], np.full(ok.sum(), j), s0[m][ok] > 0))
        return [np.concatenate(v) for v in zip(*out)]


class Field:
    """where one can walk when the sectors have the given ranges of floor and ceiling"""
    def __init__(self, m, fmin, fmax, ceil, hurt, solid, cut, jumps=None):
        self.m = m
        s0, s1 = m.s0, m.s1
        lo, hi, top = np.maximum(fmin[s0], fmin[s1]), np.maximum(fmax[s0], fmax[s1]), np.minimum(ceil[s0], ceil[s1])
        bad = m.blocks | (top - lo < HEIGHT)
        self.low, self.high, self.ceil = fmin[m.sector], fmax[m.sector], ceil[m.sector]
        k = m.hardOf
        self.solid = self.ceil - self.low < HEIGHT
        self.solid[k] |= np.logical_or.reduceat(bad[m.hardLine], m.hardAt)
        self.low[k] = np.maximum(self.low[k], np.maximum.reduceat(np.where(bad, -1e9, lo)[m.hardLine], m.hardAt))
        self.high[k] = np.maximum(self.high[k], np.maximum.reduceat(np.where(bad, -1e9, hi)[m.hardLine], m.hardAt))
        self.ceil[k] = np.minimum(self.ceil[k], np.minimum.reduceat(np.where(bad, 1e9, top)[m.hardLine], m.hardAt))
        self.solid[solid] = True
        w = np.full(m.n, 2)
        w[m.softCell[bad[m.softLine] | (np.abs(fmin[s0] - fmin[s1]) > STEP)[m.softLine]]] = 3
        w[hurt[m.sector]] = 9
        self.weight = w
        self.cut = cut
        a = np.arange(m.n)
        self.ok = np.zeros((m.n, 8), bool)
        for j, d in enumerate(m.dirs):
            b = np.clip(a + d, 0, m.n - 1)
            self.ok[:, j] = ~self.solid[b] & (self.low[b] - self.high <= STEP) & (self.ceil[b] - np.maximum(self.low, self.low[b]) >= HEIGHT)
        self.free = self.ok.copy()  # before the teleporters are taken out
        for c, j, _ in cut:
            self.ok[c, j] = False
        self.leaps = None if jumps is None else self.find_leaps(jumps)

    def find_leaps(self, bad):
        """jumps over gaps and onto edges: starts of the lists, goals, costs"""
        m, edge = self.m, np.zeros(self.m.n, bool)
        for d in m.dirs:
            b = np.clip(np.arange(m.n) + d, 0, m.n - 1)
            edge |= ~self.solid & ~self.solid[b] & (np.abs(self.low[b] - self.low) > STEP)
        a = np.flatnonzero(edge)
        out = []
        for speed, turn in [(v, t) for v in (34, 22, 13) for t in range(24)]:
            ux, uy = math.cos(turn * math.pi / 12) * speed, math.sin(turn * math.pi / 12) * speed
            alive, z, vz = np.ones(len(a), bool), self.low[a].astype(float), np.full(len(a), 34.0)
            for k in range(1, 25):
                vz -= 4
                z += vz
                c = m.cells(m.cx[a] + ux * k, m.cy[a] + uy * k)
                alive &= (c >= 0) & (c < m.n)
                c = np.clip(c, 0, m.n - 1)
                bump = z > self.ceil[c] - HEIGHT  # the head hits the ceiling
                z = np.where(bump, self.ceil[c] - HEIGHT, z)
                vz = np.where(bump, np.minimum(vz, 0), vz)
                alive &= ~self.solid[c] & (self.low[c] - z <= STEP)
                land = alive & (z <= self.low[c]) & (k > 2)
                out.append((a[land], c[land], np.full(land.sum(), 300 + 25 * k)))
                alive &= ~land
        for d in m.dirs:  # up a high edge, pressed against it: a jump of 128 and a step on top
            for n in (2, 3):
                b = np.clip(a + d * n, 0, m.n - 1)
                up = self.low[b] - self.low[a]
                good = (up > STEP) & (up < 196) & ~self.solid[b] & ~self.solid[np.clip(a + d, 0, m.n - 1)] & ~self.solid[np.clip(a + 2 * d, 0, m.n - 1)]
                good &= np.minimum(self.ceil[a], self.ceil[b]) - HEIGHT >= np.maximum(self.low[b], self.low[a] + np.maximum(up - STEP, 0))
                good &= self.low[np.clip(a + d, 0, m.n - 1)] <= self.low[b]
                out.append((a[good], b[good], np.full(good.sum(), 560)))
        src, dst, cost = [np.concatenate(v) for v in zip(*out)]
        good = src != dst
        for x, y in bad:  # tried in vain
            good &= np.hypot(m.cx[dst] - x, m.cy[dst] - y) > 60
        o = np.argsort(src[good], kind="stable")
        src, dst, cost = src[good][o], dst[good][o], cost[good][o]
        return np.searchsorted(src, np.arange(m.n + 1)), dst, cost

    def search(self, start, tele):
        """cheapest ways from a cell. tele: cell -> cell or -1"""
        m = self.m
        dist, parent = np.full(m.n, FAR), np.full(m.n, -1)
        dist[start] = 0
        todo = np.array([start])
        while len(todo):  # the nearest first, all within one step of cost at a time
            d = dist[todo]
            k = d < d.min() + 14
            f, later = todo[k], todo[~k]
            nb = f[:, None] + m.dirs
            cost = dist[f][:, None] + m.base * self.weight[nb]
            good = self.ok[f] & (cost < dist[nb])
            idx, c, src = nb[good], cost[good], np.broadcast_to(f[:, None], nb.shape)[good]
            t = tele[f]
            if (t >= 0).any():
                k = (t >= 0) & (dist[f] + 40 < dist[t])
                idx, c, src = np.concatenate([idx, t[k]]), np.concatenate([c, dist[f][k] + 40]), np.concatenate([src, f[k]])
            if self.leaps:
                at, goals, costs = self.leaps
                k = f[at[f + 1] > at[f]]
                if len(k):
                    n = at[k + 1] - at[k]
                    e = np.repeat(at[k] - np.concatenate([[0], np.cumsum(n)[:-1]]), n) + np.arange(n.sum())
                    s, g = np.repeat(k, n), goals[e]
                    t = dist[s] + costs[e]
                    k = t < dist[g]
                    idx, c, src = np.concatenate([idx, g[k]]), np.concatenate([c, t[k]]), np.concatenate([src, s[k]])
            o = np.argsort(-c, kind="stable")
            dist[idx[o]] = c[o]
            parent[idx[o]] = src[o]
            todo = np.unique(np.concatenate([later, idx]))
        return dist, parent

    def walkable(self, x0, y0, x1, y1, weight=3):
        """is the straight way free? checked cell by cell"""
        m = self.m
        n = int(math.hypot(x1 - x0, y1 - y0) / 10) + 2
        t = np.linspace(0, 1, n)
        c = m.cells(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
        if (c < 0).any() or (c >= m.n).any():
            return False
        a, b = c[:-1], c[1:]
        k = a != b
        a, b = a[k], b[k]
        if not len(a):
            return True
        d = b - a
        j = np.select([d == v for v in m.dirs], range(8), -1)
        return bool((j >= 0).all() and self.ok[a, j].all() and (self.weight[b] <= weight).all())


Trigger = collections.namedtuple("Trigger", "line special stands steps")  # stands: cell, aim x, aim y; steps: cell, direction


class Robot:
    def __init__(self, g, a):
        self.g, self.e, self.a = g, g.e, a
        self.special = specials()
        self.events, self.frame, self.shots = [], 0, []
        self.last = 0
        self.deaths = 0
        self.wrote = 0

    # ---- the state of the game ----

    def game(self, f): return self.e.u32(self.g.S["game"] + self.g.O["Game." + f])

    def say(self, *t):
        s = " ".join(map(str, t))
        self.events.append((self.game("time"), s))
        if not self.a.quiet:
            print(f"  [{self.game('time') / 30:6.1f}s] {s}", flush=True)

    def observe(self):
        O, S = self.g.O, self.g.S
        raw = self.e.read(S["player"], O["Player"])
        f = lambda n: struct.unpack_from(">f", raw, O["Player.body"] + O["Body." + n])[0]
        h = lambda n, t=">h": struct.unpack_from(t, raw, O["Player." + n])[0]
        self.px, self.py, self.pz, self.vx, self.vy, self.vz = map(f, ("x", "y", "z", "vx", "vy", "vz"))
        self.ground = raw[O["Player.body"] + O["Body.ground"]]
        self.wall = struct.unpack_from(">I", raw, O["Player.body"] + O["Body.wall"])[0]
        self.yaw, self.health, self.armor, self.coins, self.cool, self.swap, self.dead = map(h, ("yaw", "health", "armor", "coins", "cool", "swap", "dead"))
        self.keys, self.weapon, self.nextWeapon = (raw[O["Player." + n]] for n in ("keys", "weapon", "nextWeapon"))
        self.owned = struct.unpack_from(">H", raw, O["Player.owned"])[0]
        t = self.g.table(self.map.sectorsAt, self.map.nSectors, "Sector")
        self.floor, self.ceil = t("floor", ">f4").astype(np.float64), t("ceil", ">f4").astype(np.float64)
        self.sectorSpecial, self.hasMover = t("special", "u1").copy(), t("mover", ">u4") != 0
        if self.frame % 2 == 0 or self.mobs is None:
            used = self.e.u32(S["mobsUsed"])
            n = max(used, 0 if self.mobs is None else len(self.mobs["state"]))  # never shorter: after a death the game begins again with fewer
            t = self.g.table(S["mobs"], max(n, 1), "Mob")
            b = O["Mob.body"]
            col = lambda name, kind: np.ndarray((max(n, 1),), kind, t("kind", "u1").base, b + O["Body." + name], (O["Mob"],))
            self.mobs = {"kind": t("kind", "u1"), "state": t("state", "u1") * (np.arange(max(n, 1)) < used).astype(np.uint8), "friendly": t("friendly", "u1"), "health": t("health", ">i2"), "x": col("x", ">f4").astype(float), "y": col("y", ">f4").astype(float), "z": col("z", ">f4").astype(float)}
            self.mobs["radius"] = np.ndarray((max(n, 1),), ">f4", t("kind", "u1").base, b + 24, (O["Mob"],)).astype(float)
            self.mobs["height"] = np.ndarray((max(n, 1),), ">f4", t("kind", "u1").base, b + 28, (O["Mob"],)).astype(float)

    def movers(self):
        O = self.g.O
        t = self.g.table(self.g.S["movers"], 160, "Mover")
        s = t("s", ">u4")
        what = ["", "DOOR", "DOOR_STAY", "DOOR_CLOSE", "DOOR_CLOSE30", "LIFT", "LIFT_ALWAYS", "LIFT_STOP", "FLOOR_TO", "CEIL_TO", "CRUSH", "CRUSH_STOP"]
        out = {}
        for i in np.flatnonzero(s):
            w = int(t("what", "u1")[i])
            out[(int(s[i]) - self.map.sectorsAt) // O["Sector"]] = dict(what=what[w] if w < len(what) else "?", low=float(t("low", ">f4")[i]), high=float(t("high", ">f4")[i]), dir=int(t("dir", "i1")[i]), time=int(t("time", ">i2")[i]), before=int(t("before", "i1")[i]))
        return out

    # ---- the title and the start of a level ----

    def tap(self, x=0, y=0, buttons=0):
        w = buttons << 16 | (x & 255) << 8 | y & 255
        self.g.tick(w), self.g.tick(w), self.g.tick(0), self.g.tick(0)

    def choose(self, number, skill, count):
        while self.game("state") != 0 or self.game("leave") or self.game("stateTime") < 8:
            self.g.tick(0)
        assert self.game("menu") == 0
        while self.game("skill") != skill:
            self.tap(x=80)
        if self.game("number") != number:
            self.tap(y=-80)
            assert self.game("menu") == 1, "the title's menu is different now"
            step = 80 if (number - self.game("number")) % count <= count // 2 else -80
            for _ in range(count + 1):
                if self.game("number") == number:
                    break
                self.tap(x=step)
        assert self.game("number") == number and self.game("skill") == skill, "the title's menu is different now"
        self.tap(buttons=START)
        while self.game("state") != 1 or self.game("leave") or self.game("time") < 2:
            self.g.tick(0)

    def begin(self):
        """a level has started"""
        self.map = Map(self.g)
        self.mobs, self.goal, self.path, self.all, self.dAll = None, None, None, None, None
        self.fields, self.causes, self.stageOf = None, None, None
        self.fired, self.banned = collections.Counter(), {}
        self.traps, self.pits, self.pit = {}, {}, {}
        self.closure = None
        self.waiting = 0
        self.replanAt = 0
        self.lastUse = -100
        self.target = None
        self.history = collections.deque(maxlen=90)
        self.stuck, self.stuckAt, self.hopeless = 0, [], 0
        self.sigma, self.strafe, self.flip, self.patience = 0.0, 1, 0, 0
        self.escape = 0
        self.ignore = {}
        self.noted = set()
        self.passed = set()
        self.bans, self.pardons = {}, collections.Counter()  # lines that could not be used, since when, how often tried again
        self.badLeaps, self.missed = [], collections.Counter()
        self.lastHealth, self.vain = {}, collections.Counter()  # how long each foe was shot at for nothing
        self.climb = False
        self.run, self.runWait = None, 0  # the run-up to a jump
        self.again = False  # the next plan is to choose the goal anew
        self.jumpMode, self.leap, self.leapFrame = False, None, 0
        self.observe()
        self.make_triggers()

    # ---- triggers ----

    def line_specials(self):
        return self.g.table(self.map.at, self.map.nLines, "Line")("special", "u1").copy()

    def make_triggers(self):
        m = self.map
        sp = self.line_specials()
        self.triggers, self.covers = {}, {}
        for i in np.flatnonzero(sp):
            p = self.special.get(int(sp[i]))
            if not p or "ONLY_FOES" in p.how:
                continue
            stands, steps = [], []
            nx, ny = m.dy[i] / m.length[i], -m.dx[i] / m.length[i]
            if "USE" in p.how:
                n = max(int(m.length[i] / 90), 1)
                for t in [0.5] + [(k + 0.5) / n for k in range(n)] + [0.2, 0.8]:
                    for d in (62, 85, 110, 140, 160, 178):
                        for turn in (0, 0.5, -0.5):
                            c, s = math.cos(turn), math.sin(turn)
                            ax, ay = m.x[i] + m.dx[i] * t, m.y[i] + m.dy[i] * t
                            stands.append((ax + (nx * c - ny * s) * d, ay + (nx * s + ny * c) * d, ax, ay))
            if "SHOOT" in p.how:
                for d in range(80, 2400, 80):
                    for turn in (0, 0.35, -0.35, 0.7, -0.7):
                        c, s = math.cos(turn), math.sin(turn)
                        ax, ay = m.x[i] + m.dx[i] * 0.5, m.y[i] + m.dy[i] * 0.5
                        stands.append((ax + (nx * c - ny * s) * d, ay + (nx * s + ny * c) * d, ax, ay))
            if stands:
                keep = []
                for x, y, ax, ay in stands:
                    k = m.cell(x, y)
                    if not 0 <= k < m.n or not (m.x0 < x < m.x0 + m.w * CELL):
                        continue
                    x, y = m.middle(k)
                    if "SHOOT" not in p.how and math.hypot(ax - x, ay - y) > 172:  # the reach of the use button is 192
                        continue
                    if self.first_line(x, y, ax, ay, i):
                        keep.append((k, ax, ay))
                stands = keep
            if "WALK" in p.how:
                c, j, front = m.crossings(i)
                if p.what == "TELEPORT":
                    c, j = c[front], j[front]
                steps = [c, j]
            self.triggers[int(i)] = Trigger(int(i), p, stands, steps)
        self.cut, self.cross = [], {}
        for i, t in self.triggers.items():
            if t.special.what != "TELEPORT":
                continue
            to = next(((x, y) for k, x, y, _ in m.spawns if k == KIND["EXITPOINT"] and m.sectorTag[int(m.sector_at([x], [y])[0])] == m.tag[i]), None)
            if to is None:
                self.say(f"teleporter line {i} has no goal, tag {m.tag[i]}")
                continue
            self.cut.append((t.steps[0], t.steps[1], (i, m.cell(*to))))

    def first_line(self, x, y, ax, ay, i):
        """does the way from x, y to a point on line i meet nothing solid before?"""
        m = self.map
        dx, dy = ax - x, ay - y
        a = (x - m.x) * m.dy - (y - m.y) * m.dx
        if a[i] <= 0:
            return False
        b = dx * m.dy - dy * m.dx
        with np.errstate(divide="ignore", invalid="ignore"):
            t = -a / b
            u = ((x + dx * t - m.x) * m.dx + (y + dy * t - m.y) * m.dy) / m.length ** 2
        hit = (t > 0) & (t < 0.985) & (u >= 0) & (u <= 1) & ~m.two
        return not hit.any()

    def need(self, i):
        """the key for line i: its own, or that of a locked cover right in front of it"""
        if self.triggers[i].special.key:
            return self.triggers[i].special.key
        if i not in self.covers:
            m, found = self.map, set()
            for k, ax, ay in self.triggers[i].stands[:6]:
                x, y = m.middle(k)
                dx, dy = ax - x, ay - y
                a, b = (x - m.x) * m.dy - (y - m.y) * m.dx, dx * m.dy - dy * m.dx
                with np.errstate(divide="ignore", invalid="ignore"):
                    t = -a / b
                    u = ((x + dx * t - m.x) * m.dx + (y + dy * t - m.y) * m.dy) / m.length ** 2
                hit = {int(j) for j in np.flatnonzero((t > 0) & (t < 0.985) & (u >= 0) & (u <= 1)) if j in self.triggers and self.triggers[j].special.key and "USE" in self.triggers[j].special.how}
                found = found & hit if found else hit
                if not hit:
                    found = set()
                    break
            self.covers[i] = found
        return next((self.triggers[j].special.key for j in self.covers[i] if self.lineSpecial[j]), 0)

    def use_hits(self, yaw):
        """the line that the use button would reach, like use_line in world.c"""
        m = self.map
        fx, fy = math.cos(yaw * math.pi / 32768), math.sin(yaw * math.pi / 32768)
        a = (self.px - m.x) * m.dy - (self.py - m.y) * m.dx
        b = fx * m.dy - fy * m.dx
        with np.errstate(divide="ignore", invalid="ignore"):
            t = -a / b
            u = ((self.px + fx * t - m.x) * m.dx + (self.py + fy * t - m.y) * m.dy) / m.length ** 2
        near = np.flatnonzero((np.abs(b) > 0.001) & (t > 0) & (t < 185) & (u >= 0) & (u <= 1))
        for i in near[np.argsort(t[near])]:
            p = self.special.get(int(self.lineSpecial[i]))
            if p and "USE" in p.how:
                return int(i) if a[i] >= 0 else -1
            if not m.two[i] or min(self.ceil[m.s0[i]], self.ceil[m.s1[i]]) <= max(self.floor[m.s0[i]], self.floor[m.s1[i]]):
                return -1
        return -1

    def sight(self, x1, y1, z1, z0=None, ignore=-1):
        """is the straight way from the eye free?"""
        m = self.map
        x0, y0, z0 = self.px, self.py, self.pz + 126 if z0 is None else z0
        dx, dy = x1 - x0, y1 - y0
        a = (x0 - m.x) * m.dy - (y0 - m.y) * m.dx
        c = (x1 - m.x) * m.dy - (y1 - m.y) * m.dx
        k = np.flatnonzero((a > 0) != (c > 0))
        t = a[k] / (a[k] - c[k])
        u = ((x0 + dx * t - m.x[k]) * m.dx[k] + (y0 + dy * t - m.y[k]) * m.dy[k]) / m.length[k] ** 2
        on = (u >= 0) & (u <= 1) & (k != ignore)
        k, t = k[on], t[on]
        if not m.two[k].all():
            return False
        z = z0 + (z1 - z0) * t
        s, o = m.s0[k], m.s1[k]
        return not ((z < np.maximum(self.floor[s], self.floor[o])) | (z > np.minimum(self.ceil[s], self.ceil[o]))).any()

    # ---- what triggers do: world.c in short ----

    def find(self, s, goal, line, floor, ceil):
        near = [o for o in self.map.near[s] if o != s]
        f = floor[s]
        if goal == "PLUS24": return f + 72
        if goal == "PLUS32": return f + 96
        if goal == "PLUS512": return f + 1536
        if goal == "PLUS_TEX": return f + 72
        if goal == "LOWEST": return min([f] + [floor[o] for o in near])
        if goal in ("HIGHEST", "HIGHEST8"): return max([floor[o] for o in near], default=f) + (24 if goal == "HIGHEST8" else 0)
        if goal == "NEXT": return min([floor[o] for o in near if floor[o] > f], default=f)
        if goal in ("LOW_CEIL", "LOW_CEIL8"): return min([ceil[s]] + [ceil[o] for o in near]) - (24 if goal == "LOW_CEIL8" else 0)
        if goal == "HIGH_CEIL": return max([ceil[o] for o in near], default=ceil[s])
        return f

    def effects(self, i, p, floor, ceil):
        """-> (sector, lowest floor, highest floor, highest ceiling) of what trigger i could change"""
        m, out = self.map, []
        door = lambda s: min([ceil[o] for o in m.near[s]], default=ceil[s]) - 12
        if "HERE" in p.how:
            s = int(m.s1[i])
            return [(s, floor[s], floor[s], max(ceil[s], door(s)))]
        if not m.tag[i]:
            return []
        for s in np.flatnonzero(m.sectorTag == m.tag[i]):
            s, f, c = int(s), floor[s], ceil[s]
            if p.what in ("DOOR", "DOOR_STAY", "DOOR_CLOSE30"):
                out.append((s, f, f, max(c, door(s))))
            elif p.what == "LIFT":
                out.append((s, self.find(s, "LOWEST", i, floor, ceil), f, c))
            elif p.what == "LIFT_ALWAYS":
                out.append((s, self.find(s, "LOWEST", i, floor, ceil), max(f, self.find(s, "HIGHEST", i, floor, ceil)), c))
            elif p.what == "FLOOR_TO":
                to = self.find(s, p.goal, i, floor, ceil)
                out.append((s, min(f, to), max(f, to), c))
            elif p.what == "CEIL_TO" and p.goal == "HIGH_CEIL":
                out.append((s, f, f, max(c, self.find(s, "HIGH_CEIL", i, floor, ceil))))
            elif p.what == "STAIRS":
                g = self.g.table(m.sectorsAt, m.nSectors, "Sector")
                mat, seen, h = self.floor_mats(), {s}, f
                while s is not None:
                    h += int(p.goal) * 3
                    out.append((s, floor[s], max(h, floor[s]), ceil[s]))
                    nxt = [int(m.s1[k]) for k in m.linesOf[s] if m.two[k] and m.s0[k] == s and int(m.s1[k]) not in seen and mat[int(m.s1[k])] == mat[s]]
                    s = nxt[0] if nxt else None
                    seen.add(s)
            elif p.what == "DONUT":
                ring = next((o for o in m.near[s]), None)
                outside = [o for o in m.near[ring] if o != s] if ring is not None else []
                if outside:
                    to = floor[outside[0]]
                    out += [(ring, min(floor[ring], to), max(floor[ring], to), ceil[ring]), (s, min(f, to), max(f, to), c)]
        return out

    def floor_mats(self):
        m = self.map
        size = self.g.O["Sector"]
        raw = self.e.read(m.sectorsAt, m.nSectors * size)
        return np.ndarray((m.nSectors,), "u1", raw, 8, (size,)).copy()  # floorMat follows floor and ceil

    def reaches(self, t, dist, field):
        """cheapest place from which a trigger can be set off: (cost, cell, direction or aim) or None"""
        best = None
        for k, ax, ay in t.stands:
            if dist[k] < FAR and (best is None or dist[k] < best[0]) and t.line not in self.banned:
                if "SHOOT" in t.special.how:
                    z = field.low[k] + 104
                    x, y = self.map.middle(k)
                    save = self.px, self.py
                    self.px, self.py = x, y
                    ok = self.sight(ax, ay, z, z, t.line)
                    self.px, self.py = save
                    if not ok:
                        continue
                best = (int(dist[k]), k, (ax, ay))
        if len(t.steps) and len(t.steps[0]) and t.line not in self.banned:
            c, j = t.steps
            ok = (dist[c] < FAR) & field.free[c, j]
            if ok.any():
                k = np.flatnonzero(ok)[np.argmin(dist[c[ok]])]
                if best is None or dist[c[k]] < best[0]:
                    best = (int(dist[c[k]]), int(c[k]), int(j[k]))
        return best

    # ---- planning ----

    def ranges(self, keys):
        """floors and ceilings now, at the end of what moves, and with every manual door open for which there is a key"""
        m = self.map
        lo, hi, ceil = self.floor.copy(), self.floor.copy(), self.ceil.copy()
        for s, v in self.movers().items():
            if v["what"] in ("LIFT", "LIFT_ALWAYS"):
                lo[s], hi[s] = v["low"], v["high"]
            elif v["what"] == "FLOOR_TO":
                lo[s], hi[s] = v["low"], v["low"]
            elif v["what"] in ("DOOR", "DOOR_STAY", "DOOR_CLOSE30", "CRUSH", "CEIL_TO"):
                ceil[s] = max(ceil[s], v["high"])
        self.manual(lo, hi, ceil, keys)
        return lo, hi, ceil

    def manual(self, lo, hi, ceil, keys):
        for i, t in self.triggers.items():
            p = t.special
            if "HERE" in p.how and "USE" in p.how and self.lineSpecial[i] and (not p.key or p.key & keys) and i not in self.banned:
                for s, a, b, c in self.effects(i, p, lo, ceil):
                    ceil[s] = max(ceil[s], c)

    def solids(self):
        """cells that scenery stands on"""
        m, k = self.map, self.mobs
        out, near = [], []
        for i in np.flatnonzero(k["state"] == SCENE):
            barrel = k["kind"][i] == KIND["BARREL"]
            if not barrel and KINDS[k["kind"][i]] in ("CANDLE", "FLAT_GOOMBA", "FLAT_FLYGUY", "FLAT_AMP"):
                continue
            r = k["radius"][i] + (48 if not barrel else 90)
            c = m.cell(k["x"][i], k["y"][i])
            n = int(r / CELL) + 1
            a = (c + np.arange(-n, n + 1)[:, None] * m.w + np.arange(-n, n + 1)[None]).ravel()
            a = a[(a >= 0) & (a < m.n)]
            a = a[np.hypot(m.cx[a] - k["x"][i], m.cy[a] - k["y"][i]) < r]
            (near if barrel else out).append(a)
        cat = lambda v: np.concatenate(v) if v else np.zeros(0, np.int64)
        return cat(out), cat(near)

    def one_way(self, keys, opened):
        """steps into closed doors from a side where nobody can open them"""
        m, out = self.map, []
        doors = collections.defaultdict(set)
        for i, t in self.triggers.items():
            if "HERE" in t.special.how and "USE" in t.special.how and self.lineSpecial[i] and (not t.special.key or t.special.key & keys):
                doors[int(m.s1[i])].add(i)
        for s, good in doors.items():
            if self.ceil[s] - self.floor[s] >= HEIGHT or self.hasMover[s] or s in opened:
                continue
            for i in m.linesOf[s]:
                if i not in good and m.two[i] and m.s0[i] != m.s1[i]:
                    if i not in self.cross:
                        self.cross[i] = m.crossings(i)
                    c, j, front = self.cross[i]
                    k = front if m.s1[i] == s else ~front
                    out.append((c[k], j[k]))
        return out

    def field(self, lo, hi, ceil, keys=None, opened=()):
        hurt = np.isin(self.sectorSpecial, (4, 5, 7, 11, 16, 20))
        solid, barrels = self.solids()
        if self.pits and int(self.map.sector[self.map.cell(self.px, self.py)]) not in self.pits:
            lo = lo.copy()
            for k, z in self.pits.items():
                if hi[k] <= z + 1:
                    solid = np.concatenate([solid, np.flatnonzero(self.map.sector == k)])
                else:
                    lo[k] = hi[k]
        extra = [c for c in self.banned if isinstance(c, tuple) and c[0] == "cells" for c in c[1]]
        f = Field(self.map, lo, hi, ceil, hurt, np.concatenate([solid, np.array(extra, np.int64)]) if extra else solid, self.cut, self.badLeaps if self.jumpMode else None)
        f.weight[barrels] = np.maximum(f.weight[barrels], 8)
        tele = np.full(self.map.n, -1)
        for c, j, (i, to) in self.cut:
            if self.lineSpecial[i] and i not in self.banned:
                ok = f.free[c, j]
                tele[c[ok]] = to
            else:
                f.ok[c, j] = f.free[c, j]
        f.tele = tele
        for c, j in self.one_way(self.keys if keys is None else keys, opened):
            f.ok[c, j] = f.free[c, j] = False
        return f

    def start_cell(self, f):
        m = self.map
        c = m.cell(self.px, self.py)
        for reach in (3, 8, 20):  # farther when the floor here closes the room: then away from it
            a = (c + np.arange(-reach, reach + 1)[:, None] * m.w + np.arange(-reach, reach + 1)[None]).ravel()
            a = a[(a >= 0) & (a < m.n)]
            good = a[~f.solid[a] & (f.low[a] <= self.pz + STEP) & (f.high[a] >= self.pz - 150 if self.ground else True)]
            if not len(good):
                good = a[~f.solid[a]]
            if len(good):
                break
        else:
            return c
        return int(good[np.argmin(np.hypot(m.cx[good] - self.px, m.cy[good] - self.py) + np.abs(f.low[good] - self.pz) * 0.2)])

    def items(self):
        """what lies around: (index, kind name, x, y, z)"""
        k = self.mobs
        return [(int(i), KINDS[k["kind"][i]], k["x"][i], k["y"][i], k["z"][i]) for i in np.flatnonzero((k["state"] == ITEM) & (k["kind"] < len(KINDS)))]

    def item_cells(self, x, y, z, f):
        m = self.map
        c = m.cell(x, y)
        a = (c + np.arange(-5, 6)[:, None] * m.w + np.arange(-5, 6)[None]).ravel()
        a = a[(a >= 0) & (a < m.n)]
        a = a[(np.abs(m.cx[a] - x) < 112) & (np.abs(m.cy[a] - y) < 112)]  # the game takes things at less than 100
        return a[(f.low[a] < z + 85) & (f.high[a] > z - 160)]

    def world(self):
        """everything that can be reached in the end. -> the last stage. Stage n: what can be reached with all the triggers and keys that stage n - 1 reaches"""
        key = (self.keys, tuple(self.lineSpecial), tuple(np.where(self.hasMover, 0, self.floor)), tuple(np.where(self.hasMover, 0, self.ceil)), self.jumpMode, len(self.banned), int((self.mobs["state"] == SCENE).sum()))
        self.fields = {}
        if self.closure and self.closure[0] == key:
            return len(self.closure[1]) - 1
        self.causes, self.stageOf = collections.defaultdict(list), {}
        stages = []
        self.closure = (key, stages)
        lo, hi, ceil = self.ranges(self.keys)
        keys, used = self.keys, set()
        doors = {int(self.map.s1[i]) for i, t in self.triggers.items() if "HERE" in t.special.how}

        def add(s, cause):
            if cause not in self.causes[s]:
                self.causes[s].append(cause)
            self.stageOf.setdefault(cause, len(stages) - 1)
        while True:
            stages.append((lo.copy(), hi.copy(), ceil.copy(), keys))
            f, dist, parent = self.stage(len(stages) - 1)
            new = False
            for i, t in self.triggers.items():
                p = t.special
                need = self.need(i)
                if i in used or not self.lineSpecial[i] or i in self.banned or ("HERE" in p.how and "USE" in p.how) or p.what in ("DOOR_CLOSE", "CRUSH", "CRUSH_STOP", "LIFT_STOP", "LIGHT", "BLINK", "EXIT", "EXIT_SECRET", "TELEPORT"):
                    continue
                if need and not need & keys or not self.reaches(t, dist, f):
                    continue
                used.add(i)
                for s, a, b, c in self.effects(i, p, self.floor, self.ceil):
                    if a < lo[s] or b > hi[s] or c > ceil[s]:
                        lo[s], hi[s], ceil[s] = min(lo[s], a), max(hi[s], b), max(ceil[s], c)
                        new = True
                    if s in doors:  # a door that opened from one side only
                        new = True
                        doors.remove(s)
                    add(s, ("line", i))
            for i, name, x, y, z in self.items():
                if name.startswith("KEY_"):
                    k = {"KEY_BLUE": 1, "KEY_RED": 2, "KEY_YELLOW": 4}[name]
                    c = self.item_cells(x, y, z, f)
                    if not keys & k and len(c) and (dist[c] < FAR).any():
                        keys |= k
                        new = True
                        for j, t in self.triggers.items():
                            if t.special.key & k and "HERE" in t.special.how:
                                add(int(self.map.s1[j]), ("item", i))
                        self.manual(lo, hi, ceil, keys)
            if self.level in ("E1M8", "E4M6", "E4M8") and "boss" not in used:
                k = self.mobs
                b = np.flatnonzero((k["kind"] == KIND[BOSSES[self.level]]) & (k["state"] >= SLEEP) & (k["state"] <= HURT))
                if len(b):
                    used.add("boss")
                    for s in np.flatnonzero(self.map.sectorTag == self.boss_tag()):
                        s = int(s)
                        if self.level == "E4M6":
                            ceil[s] = max(ceil[s], min([self.ceil[o] for o in self.map.near[s]], default=0) - 12)
                        else:
                            lo[s] = min(lo[s], self.find(s, "LOWEST", None, self.floor, self.ceil))
                        add(s, ("boss", 0))
                    new = True
            if not new:
                return len(stages) - 1

    def stage(self, n):
        """field, costs and ways of one stage, seen from where the player is"""
        if n not in self.fields:
            lo, hi, ceil, keys = self.closure[1][n]
            opened = {s for s, v in self.causes.items() if any(c[0] == "line" and self.stageOf[c] < n for c in v)}
            f = self.field(lo, hi, ceil, keys, opened)
            self.fields[n] = (f, *f.search(self.start_cell(f), f.tele))
        return self.fields[n]

    def unreachable(self):
        """things and secrets that the last stage does not reach"""
        n = self.world()
        f, dist, _ = self.stage(n)
        self.all, self.dAll = f, dist
        out = []
        for i, name, x, y, z in self.items():
            c = self.item_cells(x, y, f.low[self.map.cell(x, y)], f)
            if not len(c) or not (dist[c] < FAR).any():
                out.append(f"{name} {x:.0f},{y:.0f}")
        for s in np.flatnonzero(self.sectorSpecial == 9):
            if not ((self.map.sector == s) & (dist < FAR)).any():
                c = np.flatnonzero(self.map.sector == s)
                out.append(f"secret sector {s}" + (f" at {self.map.cx[c].mean():.0f},{self.map.cy[c].mean():.0f}" if len(c) else ""))
        return out

    def boss_tag(self):
        if not hasattr(self, "_boss"):
            import pack
            self._boss = {}
        if self.level not in self._boss:
            import pack
            self._boss[self.level] = levels.convert(levels.Wad(), self.level, pack.Set())[1]["boss_tag"]
        return self._boss[self.level]

    def exits(self, f, dist):
        """ways out that can be reached: (cost, goal)"""
        out = []
        for i, t in self.triggers.items():
            if t.special.what in ("EXIT", "EXIT_SECRET") and self.lineSpecial[i] and i not in self.banned:
                r = self.reaches(t, dist, f)
                if r:
                    out.append((r[0] + (0 if (t.special.what == "EXIT") != self.a.secret else 10 ** 8), ("line", i), r))
        m = self.map
        for s in np.flatnonzero(self.sectorSpecial == 11):
            c = np.flatnonzero((m.sector == s) & (dist < FAR) & ~f.solid)
            if len(c) and self.level == "E1M8":
                k = int(c[np.argmin(dist[c])])
                inside = c[np.argmin(np.hypot(m.cx[c] - m.cx[c].mean(), m.cy[c] - m.cy[c].mean()))]
                out.append((int(dist[k]), ("floor", int(s)), (int(dist[inside]), int(inside), None)))
        return sorted(out, key=lambda x: x[0])

    def way(self, parent, start, end):
        p, seen = [end], 0
        while p[-1] != start and parent[p[-1]] >= 0 and seen < 20000:
            p.append(int(parent[p[-1]]))
            seen += 1
        return p[::-1]

    def plan(self):
        """chooses the next goal and the way to it, but none that one cannot come away from"""
        seen = set()
        while True:
            if not self.plan_once():
                return False
            if not self.trap():
                return True
            if self.pit:  # closed until its floor moves
                self.once(f"{self.goal} is a trap for now, no way out from there: stays away from sectors {sorted(self.pit)}")
                self.pits.update(self.pit)
                self.pit, self.goal, self.closure = {}, None, None
                self.traps.clear()
                continue
            i = self.goal[1] if self.goal[0] == "line" else ("item", self.goal[1], round(self.mobs["x"][self.goal[1]]))
            if self.goal in seen:  # there is nothing else
                if self.jumpMode:
                    return True
                self.jumpMode, self.closure, self.pits = True, None, {}
                self.say("only a trap is left without jumping: now jumps count too")
                seen.clear()
                continue
            seen.add(self.goal)
            self.once(f"{self.goal} is a trap for now: no way out from there")
            self.goal = None
            self.banned[i] = True
            self.closure = None
            if type(i) is int:
                self.bans[i] = self.frame
                self.pardons[i] -= 1  # does not count

    def trap(self):
        """True: from the end of the way there is neither a way back nor one to an exit"""
        if self.goal[0] not in ("line", "item") or self.goal[0] == "line" and self.triggers[self.goal[1]].special.what.startswith("EXIT"):
            return False
        end = int(self.path[-1])
        key = (self.goal, end, self.keys, self.jumpMode, tuple(np.where(self.hasMover, 0, self.floor)))
        if key not in self.traps:
            self.traps[key] = False
            back, _ = self.now.search(end, self.now.tele)
            if back[self.start_cell(self.now)] >= FAR and self.level not in BOSSES:
                was = self.px, self.py, self.pz, self.closure, self.fields, self.causes, self.stageOf
                self.px, self.py, self.pz, self.closure = *self.map.middle(end), float(self.f.low[end]), None
                if self.goal[0] == "item" and KINDS[self.mobs["kind"][self.goal[1]]].startswith("KEY_"):
                    self.keys |= {"KEY_BLUE": 1, "KEY_RED": 2, "KEY_YELLOW": 4}[KINDS[self.mobs["kind"][self.goal[1]]]]
                f, dist, _ = self.stage(self.world())
                out = self.exits(f, dist)
                self.keys = key[2]
                self.px, self.py, self.pz, self.closure, self.fields, self.causes, self.stageOf = was
                self.traps[key] = not out
                if not out:
                    m, free = self.map, ~self.now.solid
                    inside, whole = np.bincount(m.sector[free & (back < FAR)], minlength=m.nSectors), np.bincount(m.sector[free], minlength=m.nSectors)
                    self.pit = {int(k): float(self.floor[k]) for k in np.flatnonzero(inside > whole * 0.8) if k not in self.pits}
        return self.traps[key]

    def plan_once(self):
        self.lineSpecial = self.line_specials()
        self.path = None
        m = self.map
        for i in [i for i, t in self.bans.items() if self.frame - t > 1200]:  # another try after a while
            self.forgive(i)
        now = self.field(*self.ranges(self.keys))
        start = self.start_cell(now)
        d0, p0 = now.search(start, now.tele)
        self.now, self.d0 = now, d0
        goal = self.extras(now, d0)
        if goal:
            return self.take(goal[0], goal[1], now, p0, start)
        again, self.again = self.again, False
        if self.goal and not again and self.frame - self.goalFrame < 1500 and self.goal[0] in ("line", "item") and self.goal[1] not in self.banned:  # only a look whether the way is still good
            kind, i = self.goal
            r = None
            if kind == "line" and self.lineSpecial[i]:
                r = self.reaches(self.triggers[i], d0, now)
            elif kind == "item" and self.mobs["state"][i] == ITEM and self.mobs["kind"][i] == self.itemAt[0]:
                c = self.item_cells(self.mobs["x"][i], self.mobs["y"][i], self.mobs["z"][i], now)
                c = c[d0[c] < FAR]
                if len(c):
                    c = int(c[np.argmin(np.hypot(m.cx[c] - self.mobs["x"][i], m.cy[c] - self.mobs["y"][i]))])
                    r = int(d0[c]), c, None
            if r:
                return self.take(self.goal, r, now, p0, start)
            n = self.world()
            for j in range(n + 1 if kind == "line" and self.lineSpecial[i] else 0):  # something may still be in the way that opens on arrival
                f, dist, parent = self.stage(j)
                r = self.reaches(self.triggers[i], dist, f)
                if r:
                    s1 = self.start_cell(f)
                    if self.first_block(self.way(parent, s1, r[1]), now, j) is None:
                        return self.take(self.goal, r, f, parent, s1)
                    break
        out = self.exits(now, d0)
        if out and out[0][0] < 10 ** 8:
            return self.take(out[0][1], out[0][2], now, p0, start)
        n = self.world()
        f, dist, parent = self.stage(n)
        self.all, self.dAll = f, dist
        for _, goal, r in self.exits(f, dist)[:1]:
            return self.toward(goal, r, now, d0, p0, start, n)
        # no way out is known: a boss that can be got at, then anything that has not been tried
        k = self.mobs
        if self.level in BOSSES:
            for i in np.flatnonzero((k["kind"] == KIND[BOSSES[self.level]]) & (k["state"] >= SLEEP) & (k["state"] <= HURT)):
                c = self.near_cell(k["x"][i], k["y"][i], dist, 1200, k["z"][i], f)
                if c is not None and (self.jumpMode or dist[m.cell(k["x"][i], k["y"][i])] < FAR):
                    return self.toward(("boss", int(i)), (int(dist[c]), c, None), now, d0, p0, start, n)
        best = None
        for i, t in self.triggers.items():
            if self.fired[i] or not self.lineSpecial[i] or i in self.banned or t.special.what in ("EXIT", "EXIT_SECRET", "LIGHT", "BLINK", "TELEPORT") or self.need(i) & ~self.keys:
                continue
            r = self.reaches(t, d0, now)
            if r and (best is None or r[0] < best[1][0]):
                best = (("line", i), r)
        if best:
            return self.take(*best, now, p0, start)
        if self.bans:
            for i in list(self.bans):
                self.forgive(i)
            return self.plan_once()
        if self.pause < 10:  # floors still move, or a boss is about to fall: looks again every second for a while
            raise Later
        if not self.jumpMode:
            self.pause = 0
            self.jumpMode, self.closure, self.pits = True, None, {}
            self.say("NO WAY without jumping: now jumps count too")
            return self.plan_once()
        self.goal = None
        return False

    def forgive(self, i):
        del self.bans[i]
        self.pardons[i] += 1
        if self.pardons[i] < 4:
            self.banned.pop(i, None)
            self.closure = None

    def near_cell(self, x, y, dist, most, z=None, f=None):
        m = self.map
        d = np.hypot(m.cx - x, m.cy - y)
        if z is not None:  # not far below or above
            d = np.where(np.abs(f.low - z) < 330, d, 1e9)
        c = np.flatnonzero((d < most) & (dist < FAR))
        return int(c[np.argmin(d[c])]) if len(c) else None

    def toward(self, goal, r, now, d0, p0, start, n):
        """a goal that needs something first: finds what"""
        hopeless = set()  # nothing that can be got at does these now: then at least the doors and lifts on the way
        for depth in range(40):
            if goal[0] == "line" and self.need(goal[1]) & ~self.keys:  # a locked switch: its key first
                key = self.key_place(self.need(goal[1]))
                if key and not self.has_leap(key):
                    goal, r, n = key
            f, dist, parent = self.stage(n)
            s1 = self.start_cell(f)
            way = self.way(parent, s1, r[1])
            if type(r[2]) is int:
                way = way + [way[-1] + int(self.map.dirs[r[2]])]
            block = self.first_block(way, now, n, hopeless)
            if block is None and hopeless:
                self.once(f"blocked on the way to {goal}, but nothing opens it that can be reached: {hopeless}")
                self.closure = None
                return self.take(goal, r, f, parent, s1)
            if block is None:
                return self.take(goal, r, now, p0, start) if d0[r[1]] < FAR else self.take(goal, r, f, parent, s1)
            options = []
            for cause in block:
                kind, i = cause
                k = self.stageOf[cause]
                g, dk, _ = self.stage(k)
                if kind == "line":
                    if self.fired[i] < 12 and i not in self.banned:
                        q = self.reaches(self.triggers[i], dk, g)
                        if q:
                            options.append((q[0] + self.fired[i] * 3000 + k * 10 ** 6, cause, q, k))
                    continue
                m = self.mobs
                for b in [i] if kind == "item" else np.flatnonzero((m["kind"] == KIND[BOSSES[self.level]]) & (m["state"] >= SLEEP) & (m["state"] <= HURT)):
                    if kind == "item" and m["state"][i] != ITEM:
                        continue
                    if kind == "item":
                        c = self.item_cells(m["x"][b], m["y"][b], m["z"][b], g)
                        c = c[dk[c] < FAR]
                        c = int(c[np.argmin(np.hypot(self.map.cx[c] - m["x"][b], self.map.cy[c] - m["y"][b]))]) if len(c) else None
                    else:
                        c = self.near_cell(m["x"][b], m["y"][b], dk, 1200, m["z"][b], g)
                    if c is not None:
                        options.append((int(dk[c]) + k * 10 ** 6, (kind, int(b)), (int(dk[c]), c, None), k))
            if not options:
                hopeless |= set(block)
                continue
            _, goal, r, n = min(options, key=lambda x: x[0])
        return self.take(goal, r, *self.stage(n)[::2], self.start_cell(self.stage(n)[0]))

    def key_place(self, key):
        """-> goal, way to it, first stage in which that key can be reached"""
        for n in range(len(self.closure[1])):
            f, dist, _ = self.stage(n)
            for i, name, x, y, z in self.items():
                if name == {1: "KEY_BLUE", 2: "KEY_RED", 4: "KEY_YELLOW"}.get(key):
                    c = self.item_cells(x, y, z, f)
                    c = c[dist[c] < FAR]
                    if len(c):
                        c = int(c[np.argmin(np.hypot(self.map.cx[c] - x, self.map.cy[c] - y))])
                        return ("item", i), (int(dist[c]), c, None), n
        return None

    def has_leap(self, found):
        """is there a jump on the way to it, one that may fail? found: from key_place()"""
        _, r, n = found
        f, _, parent = self.stage(n)
        way, there = self.way(parent, self.start_cell(f), r[1]), {to for *_, (_, to) in self.cut}
        return any(b not in there and not (self.map.dirs == b - a).any() for a, b in zip(way, way[1:]))

    def first_block(self, way, now, n, without=()):
        """what opens a step of the way that is not possible now (causes from stages before n), or None. The first such step, but
        keys and what stays open come before lifts and doors that go back by themselves"""
        m, first = self.map, None
        passing = lambda x: x[0] == "line" and self.triggers[x[1]].special.what in ("LIFT", "LIFT_ALWAYS", "DOOR")
        for a, b in zip(way, way[1:]):
            d = np.flatnonzero(m.dirs == b - a)
            if not len(d) or now.ok[a, d[0]]:
                continue
            touched = {int(m.sector[c]) for c in (a, b)}
            for c in (b, a):
                for i in m.hardLine[m.first[c]:m.first[c + 1]]:
                    touched |= {int(m.s0[i]), int(m.s1[i])}
            found = [x for s in sorted(touched) for x in self.causes.get(s, []) if self.stageOf[x] < n and x not in without]
            if found:
                if not all(passing(x) for x in found):
                    return found
                first = first or found
        return first

    def once(self, text):
        if text not in self.noted:
            self.noted.add(text)
            self.say(text)

    def extras(self, now, d0):
        """things worth a detour"""
        if self.a.god:
            return None
        best = None
        for i, name, x, y, z in self.items():
            if ("item", i, round(x)) in self.banned:
                continue
            worth = 0  # how far (in cost, 10 per cell) it may be
            friendly = self.mobs["friendly"][i]
            if name in ("COIN", "COINS4", "COINS5", "COINS10", "COINS20", "COINS60"):
                worth = 0 if self.coins >= self.purse() - 10 else 900 if self.coins < 60 else 500 if self.coins < 120 else 260
                if self.coins < 25:
                    worth = 3500
                if name in ("COINS10", "COINS20", "COINS60") and self.coins < self.purse() - 40:
                    worth = max(worth, 900)
            elif name.startswith("HEART"):
                need = 100 - self.health
                worth = 250 if name == "HEART_BIT" else 0 if need < 10 else 600 + need * 60
            elif name == "MUSHROOM":
                worth = 1500
            elif name.startswith("ARMOR"):
                worth = 250 if name == "ARMOR_BIT" else 0 if self.armor >= (100 if name == "ARMOR" else 200) else 1800
            elif name.startswith("W_"):
                n = {"W_TRIPLE": 2, "W_GATLING": 3, "W_BOMBS": 4, "W_FIRE": 5, "W_STAR": 6, "W_SHELL": 7, "W_RED": 8, "W_GRAB": 9}[name]
                worth = 0 if self.owned >> n & 1 else 4000
            elif name.startswith("KEY_"):
                worth = 700
            elif name in ("P_STAR", "P_WING"):
                worth = 700
            if not worth:
                continue
            c = self.item_cells(x, y, z, now)
            c = c[(d0[c] < FAR) & ~now.solid[c]]
            if not len(c):
                continue
            k = int(c[np.argmin(np.hypot(self.map.cx[c] - x, self.map.cy[c] - y) + (now.weight[c] > 3) * 100)])
            if d0[k] <= worth and (best is None or d0[k] < best[1][0]):
                best = (("item", i), (int(d0[k]), k, None))
        return best

    def purse(self): return struct.unpack(">h", self.e.read(self.g.S["player"] + self.g.O["Player.purse"], 2))[0]

    def take(self, goal, r, f, parent, start):
        """makes goal and way current"""
        m = self.map
        way = self.way(parent, start, r[1])
        self.hop = {}
        if type(r[2]) is int:
            b = way[-1] + int(m.dirs[r[2]])
            way += [b, b + int(m.dirs[r[2]])]
        for n, (a, b) in enumerate(zip(way, way[1:])):
            if not (m.dirs == b - a).any():  # a teleporter
                for c, j, (i, to) in self.cut:
                    if to == b and (c == a).any() and self.lineSpecial[i]:
                        k = np.flatnonzero((c == a) & f.free[c, j])
                        if len(k):
                            d = int(m.dirs[j[k[0]]])
                            self.hop[n] = (*m.middle(a + 2 * d), i)
                if n not in self.hop:
                    at, goals, costs = f.leaps
                    k = [(c - 300) / 25 for g, c in zip(goals[at[a]:at[a + 1]], costs[at[a]:at[a + 1]]) if g == b]  # how long the jump takes, and so how fast it has to be
                    self.hop[n] = (*m.middle(b), "leap", math.dist(m.middle(a), m.middle(b)) / min(k), float(f.low[b]))
        p = np.array(way)
        if goal != self.goal:
            self.goalFrame = self.frame
            if goal[0] == "line":
                t = self.triggers[goal[1]]
                self.once(f"goal: line {goal[1]}, special {self.lineSpecial[goal[1]]} ({'/'.join(sorted(t.special.how))} {t.special.what}), tag {m.tag[goal[1]]}, {len(way)} cells away")
            elif goal[0] == "item":
                k = self.mobs["kind"][goal[1]]
                if not KINDS[k].startswith("COIN") and not KINDS[k].endswith("_BIT"):
                    self.once(f"goal: {KINDS[k]} at {self.mobs['x'][goal[1]]:.0f},{self.mobs['y'][goal[1]]:.0f}")
            else:
                self.once(f"goal: {goal}")
        self.goal, self.place, self.path, self.f = goal, r, p, f
        self.wayX, self.wayY = m.middle(p)
        self.at = 0
        # the lines that touch the way, to check it against the real heights in every frame
        n = m.first[p + 1] - m.first[p]
        self.wayStart = np.concatenate([[0], np.cumsum(n)])[:-1]
        self.wayLines = np.concatenate([m.hardLine[m.first[c]:m.first[c + 1]] for c in way]) if n.sum() else np.zeros(0, np.int64)
        self.wayHas = n > 0
        if goal[0] == "item":
            i = goal[1]
            self.itemAt = (self.mobs["kind"][i], round(self.mobs["x"][i]), round(self.mobs["y"][i]))
        return True

    # ---- walking ----

    def blocked_now(self):
        """index of the first step of the way that the real heights forbid, looking a little ahead"""
        m, a, b = self.map, self.at, min(self.at + 14, len(self.path) - 1)
        if b <= a:
            return None
        cells = self.path[a:b + 1]
        s = m.sector[cells]
        low, ceil = self.floor[s].copy(), self.ceil[s].copy()
        solid = ceil - low < HEIGHT
        for n, c in enumerate(cells):
            k = m.hardLine[m.first[c]:m.first[c + 1]]
            if len(k):
                lo, top = np.maximum(self.floor[m.s0[k]], self.floor[m.s1[k]]), np.minimum(self.ceil[m.s0[k]], self.ceil[m.s1[k]])
                two = ~m.blocks[k]
                solid[n] |= (top - lo < HEIGHT)[two].any()
                if two.any():
                    low[n], ceil[n] = max(low[n], lo[two].max()), min(ceil[n], top[two].min())
        low[0] = max(low[0], self.pz) if self.ground else low[0]
        for n in range(len(cells) - 1):
            if a + n in self.hop or not (m.dirs == cells[n + 1] - cells[n]).any():
                return None
            if solid[n + 1] or low[n + 1] - low[n] > STEP or ceil[n + 1] - max(low[n], low[n + 1]) < HEIGHT:
                return a + n
        return None

    def follow(self):
        """-> wished velocity, direction to look at (or None), buttons"""
        m, P = self.map, self.path
        self.press = 0
        if self.leap:  # in the air
            tx, ty = self.leap
            if self.ground and self.frame > self.leapFrame + 3:
                self.leap = None
                self.replanAt = 0
                if math.hypot(tx - self.px, ty - self.py) > 60:
                    at = round(tx / 60), round(ty / 60)
                    self.missed[at] += 1
                    if self.missed[at] == 3:
                        self.badLeaps.append((tx, ty))
                        self.closure = None
                        self.say(f"jump to {tx:.0f},{ty:.0f} missed three times, landed at {self.px:.0f},{self.py:.0f}")
                return 0, 0, None
            gap = math.hypot(tx - self.px, ty - self.py)
            if self.climb and self.pz < self.leapZ - STEP + 4:  # pushes on until the feet are high enough
                return self.go(tx, ty, TOP_SPEED) + (math.atan2(ty - self.py, tx - self.px) * 32768 / math.pi,)
            v = self.vz - 2
            left = max((v + math.sqrt(max(v * v + 8 * (self.pz - self.leapZ), 0))) / 4, 1)
            return self.go(tx, ty, min(TOP_SPEED, gap / left)) + (math.atan2(ty - self.py, tx - self.px) * 32768 / math.pi,)
        a, b = max(self.at - 4, 0), min(self.at + 18, len(P))
        d = np.hypot(self.wayX[a:b] - self.px, self.wayY[a:b] - self.py)
        self.at = a + int(np.argmin(d + np.arange(b - a) * -0.5))
        if d.min() > 170:
            self.replanAt = 0
            return 0, 0, None
        block = self.blocked_now()
        end = len(P) - 1
        look = None
        stop = False
        if block is not None:
            action = self.open(block)
            if action == "plan":
                self.replanAt, self.again = 0, True
                return 0, 0, None
            if action is not None:
                look = action
            end, stop = block, True
            self.waiting += 1
            if self.waiting == 450:
                self.hopeless += 1
                self.say(f"waited 15 s at {self.px:.0f},{self.py:.0f} looking {self.yaw & 0xFFFF:#x} (line {self.use_hits(self.yaw)} in reach) for the way to open: {self.describe(self.why(block))}, movers {({s: v for s, v in self.movers().items() if s in self.why(block)})}")
            if self.waiting > 450:
                self.replanAt, self.again = 0, True
                self.waiting = 0
        else:
            self.waiting = max(self.waiting - 3, 0)
        at = self.at
        if at not in self.hop:  # a jump begins with its run-up, some steps before
            at = next((n for n in sorted(self.hop) if self.at < n <= self.at + 9 and self.hop[n][2] == "leap" and math.dist((self.wayX[n], self.wayY[n]), (self.px, self.py)) < 200 and self.f.walkable(self.px, self.py, self.wayX[n], self.wayY[n], 9)), at)
        if at in self.hop:  # into the teleporter
            tx, ty, what, *how = self.hop[at]
            if what == "leap" and self.ground:
                sx, sy = self.wayX[at], self.wayY[at]
                gap = math.dist((sx, sy), (tx, ty)) + 1e-3
                ux, uy = (tx - sx) / gap, (ty - sy) / gap
                along, off = (self.px - sx) * ux + (self.py - sy) * uy, abs((self.py - sy) * ux - (self.px - sx) * uy)
                look = math.atan2(uy, ux) * 32768 / math.pi
                back = next((n for n in (140, 100, 60, 30) if self.f.walkable(sx, sy, sx - ux * n, sy - uy * n, 9)), 0)
                climb = how[1] - self.pz > STEP and gap < 110
                if climb:
                    back = 0
                rx, ry = sx - ux * back, sy - uy * back  # where the run-up begins
                if self.run != (tx, ty) and (math.dist((self.px, self.py), (rx, ry)) < 26 or off < 26 and -200 < along < -back):
                    self.run = tx, ty
                if self.run != (tx, ty):
                    self.runWait += 1
                    if self.runWait < 90:
                        return self.go(rx, ry, min(TOP_SPEED, 8 + math.dist((self.px, self.py), (rx, ry)) * 0.2)) + (look,)
                    self.run = tx, ty
                self.runWait = 0
                if along > -20 or self.vx * ux + self.vy * uy > how[0] * 0.8 and along > -40:
                    self.press |= A
                    self.leap, self.leapFrame, self.leapZ, self.run, self.climb = (tx, ty), self.frame, how[1], None, climb
                return self.go(tx, ty, min(how[0] * 1.05, TOP_SPEED)) + (look,)
            return self.go(tx, ty, TOP_SPEED) + (look,)
        hop = next((n for n in sorted(self.hop) if n >= self.at), None)
        if hop is not None:
            end = min(end, hop)
        best = min(self.at + 1, end)
        for j in (60, 45, 32, 22, 15, 10, 7, 5, 3, 2):
            j = min(self.at + j, end)
            if j <= self.at:
                break
            if self.f.walkable(self.px, self.py, self.wayX[j], self.wayY[j], max(3, int(self.f.weight[P[self.at:j + 1]].max()))):
                best = j
                break
        tx, ty = self.wayX[best], self.wayY[best]
        gap = math.hypot(tx - self.px, ty - self.py)
        speed = TOP_SPEED
        if best == end and (stop or self.goal[0] == "line" and self.place[2] is not None and type(self.place[2]) is not int):
            speed = min(TOP_SPEED, gap * 0.22) if gap > 6 else 0
        elif best < end:
            speed = min(TOP_SPEED, 16 + gap * 0.25)
        self.gap = math.hypot(self.wayX[-1] - self.px, self.wayY[-1] - self.py)
        if look is None and gap > 40:
            look = math.atan2(ty - self.py, tx - self.px) * 32768 / math.pi
        return self.go(tx, ty, speed) + (look,)

    def go(self, x, y, speed):
        dx, dy = x - self.px, y - self.py
        d = math.hypot(dx, dy) + 1e-3
        return dx / d * speed, dy / d * speed

    def why(self, block):
        """the sectors at a step of the way"""
        m, c = self.map, self.path[min(block + 1, len(self.path) - 1)]
        s = {int(m.sector[c])}
        for i in m.hardLine[m.first[c]:m.first[c + 1]]:
            s |= {int(m.s0[i]), int(m.s1[i])}
        return s

    def open(self, block):
        """something is in the way at this step: uses a door, waits, or asks for a new plan. -> direction to look at, None or 'plan'"""
        m, move = self.map, self.movers()
        around = self.why(block)
        doors = []
        for i in {k for s in around for k in m.linesOf[s]}:
            t = self.triggers.get(i)
            if t and "HERE" in t.special.how and "USE" in t.special.how and self.lineSpecial[i] and int(m.s1[i]) in around and self.ceil[m.s1[i]] - self.floor[m.s1[i]] < HEIGHT + 4:
                if (self.px - m.x[i]) * m.dy[i] - (self.py - m.y[i]) * m.dx[i] > 0:
                    if t.special.key and not t.special.key & self.keys:
                        continue
                    doors.append(i)
        if doors:
            t = lambda i: min(max(((self.px - m.x[i]) * m.dx[i] + (self.py - m.y[i]) * m.dy[i]) / m.length[i] ** 2, 0.15), 0.85)
            spot = lambda i: (m.x[i] + m.dx[i] * t(i), m.y[i] + m.dy[i] * t(i))
            i = min(doors, key=lambda i: math.hypot(spot(i)[0] - self.px, spot(i)[1] - self.py))
            v = move.get(int(m.s1[i]))
            x, y = spot(i)
            if v and v["dir"] >= 0:
                return math.atan2(y - self.py, x - self.px) * 32768 / math.pi
            if math.hypot(x - self.px, y - self.py) < 185:
                self.want_use(i)
                self.must = True
                return math.atan2(y - self.py, x - self.px) * 32768 / math.pi
            return None
        if any(s in move for s in around):
            return None
        if self.waiting < 20:
            return None
        self.waiting = 0
        self.once("way blocked at rest: " + self.describe(around))
        return "plan"

    def describe(self, sectors):
        m = self.map
        return f"sectors {({int(s): (int(self.floor[s]), int(self.ceil[s]), 'tag', int(m.sectorTag[s])) for s in sectors})} lines {({i: int(self.lineSpecial[i]) for s in sectors for i in m.linesOf[s] if self.lineSpecial[i]})}"

    def want_use(self, i):
        """presses B when it would work"""
        if self.frame - self.lastUse < 10:
            return
        if self.use_hits(self.yaw) == i:
            self.press |= B
            self.lastUse = self.frame

    # ---- goals ----

    def finish(self):
        """what to do at the goal. -> True when it is done, and direction to look at"""
        kind, i = self.goal
        if kind == "line":
            t = self.triggers[i]
            now = int(self.e.u8(self.map.at + i * self.g.O["Line"] + self.g.O["Line.special"]))
            if now == 0:
                self.fired[i] += 1
                return True, None
            if type(self.place[2]) is int:
                s = (self.px - self.map.x[i]) * self.map.dy[i] - (self.py - self.map.y[i]) * self.map.dx[i] > 0
                if self.side is not None and s != self.side and self.gap < 200:
                    self.fired[i] += 1
                    self.side = None
                    return True, None
                self.side = s
                return False, None
            ax, ay = self.place[2]
            if self.gap > 45 and not (self.gap < 90 and self.waited > 40):
                self.waited += self.gap < 90
                return False, None
            if "USE" in t.special.how and self.gap > 9 and self.waited < 150 and (self.px - self.map.x[i]) * self.map.dy[i] - (self.py - self.map.y[i]) * self.map.dx[i] <= 0:  # still behind it
                self.waited += 1
                return False, None
            look = math.atan2(ay - self.py, ax - self.px) * 32768 / math.pi
            s = [k for k, *_ in self.effects(i, t.special, self.floor, self.ceil)]
            if "USE" in t.special.how and s and self.lastUse <= self.goalFrame and self.frame - self.goalFrame < 900:  # on its way already: another press would do nothing, so wait for the end
                move = self.movers()
                if all(k in move and move[k]["what"] in ("FLOOR_TO", "CEIL_TO", "LIFT", "DOOR", "DOOR_STAY", "DOOR_CLOSE") for k in s):
                    return False, look
            self.waited += 1
            self.must = True
            if "SHOOT" in t.special.how:
                if abs(wrap(look - self.yaw)) < 200:
                    self.press |= Z if self.frame % 12 < 6 else 0
            else:
                self.want_use(i)
                other = self.use_hits(self.yaw)
                if self.waited > 50 and other >= 0 and other != i and abs(wrap(look - self.yaw)) < 300:
                    self.once(f"line {other} (special {self.lineSpecial[other]}, tag {self.map.tag[other]}) lies in front of line {i}: that one first")
                    self.want_use(other)
            if self.waited > 4 and self.lastUse > self.goalFrame and any(self.hasMover[k] for k in s):
                self.fired[i] += 1
                self.goalFrame = self.frame
                return True, None
            if self.waited > 220:
                self.once(f"LINE {i} (special {now}, tag {self.map.tag[i]}) cannot be used from {self.px:.0f},{self.py:.0f}, looking at {ax:.0f},{ay:.0f}, would hit {self.use_hits(self.yaw)}")
                self.banned[i] = True
                self.bans[i] = self.frame
                self.closure = None
                return True, None
            return False, look
        if kind == "item":
            k = self.mobs
            if i >= len(k["state"]) or k["state"][i] != ITEM or k["kind"][i] != self.itemAt[0] or abs(k["x"][i] - self.itemAt[1]) + abs(k["y"][i] - self.itemAt[2]) > 40:  # gone, or it rolled away
                return True, None
            if self.gap < 30:
                self.waited += 1
                self.lean = k["x"][i], k["y"][i]
                if self.waited > 45:
                    if not self.mobs["friendly"][i]:
                        self.once(f"item {KINDS[k['kind'][i]]} at {k['x'][i]:.0f},{k['y'][i]:.0f} cannot be taken (health {self.health}, coins {self.coins})")
                    self.banned[("item", i, round(k["x"][i]))] = []
                    return True, None
            return False, None
        if kind == "boss":
            return not SLEEP <= self.mobs["state"][i] <= HURT, None
        return False, None

    # ---- fighting ----

    def fight(self):
        """-> index of the foe to shoot at, or None"""
        k = self.mobs
        if self.frame % 3 and self.target is not None:
            i = self.target
            return i if SLEEP <= k["state"][i] <= HURT or k["kind"][i] == KIND["BARREL"] and k["state"][i] == SCENE else None
        alive = (k["state"] >= SLEEP) & (k["state"] <= HURT)
        dx, dy = k["x"] - self.px, k["y"] - self.py
        d = np.hypot(dx, dy)
        limit = np.where(k["state"] == SLEEP, 2300, 3600)
        if self.a.god:
            limit = np.where(k["state"] == SLEEP, 1000, 1500)
            if self.level in BOSSES:
                limit = np.where(k["kind"] == KIND[BOSSES[self.level]], 5000, limit)
        near = np.flatnonzero(alive & (d < limit))
        near = near[np.argsort(d[near])][:10]
        best, least = None, 1e9
        for i in near:
            if self.ignore.get(int(i), 0) > self.frame:
                continue
            z = k["z"][i] + k["height"][i] * 0.6
            if not self.sight(k["x"][i], k["y"][i], z):
                continue
            off = abs(wrap(math.atan2(dy[i], dx[i]) * 32768 / math.pi - self.yaw))
            if self.a.god and off > 0x2800 and d[i] > 260 and not (self.level in BOSSES and k["kind"][i] == KIND[BOSSES[self.level]]):
                continue
            score = d[i] + off * 0.08 - (400 if i == self.target else 0)
            if score < least:
                best, least = int(i), score
        # a barrel with foes around it is the better target
        if best is not None and not self.a.god:
            for i in np.flatnonzero((k["kind"] == KIND["BARREL"]) & (k["state"] == SCENE) & (d > 620) & (d < 2600)):
                if (np.hypot(k["x"][near] - k["x"][i], k["y"][near] - k["y"][i]) < 260).any() and self.sight(k["x"][i], k["y"][i], k["z"][i] + 66):
                    best = int(i)
                    break
        return best

    def fight_moves(self, i, vx, vy):
        """-> velocity, look, buttons while fighting foe i. vx, vy: what the way wants"""
        k = self.mobs
        dx, dy = k["x"][i] - self.px, k["y"][i] - self.py
        d = math.hypot(dx, dy) + 1e-3
        speed = {0: 0, 1: 150, 2: 150, 3: 150, 4: 75, 5: 95, 6: 80}.get(self.weapon, 0)
        look = math.atan2(dy, dx) * 32768 / math.pi
        off = abs(wrap(look - self.yaw))
        aim = math.atan2(k["radius"][i] * 0.8 + d * 0.06, d) * 32768 / math.pi
        buttons = 0
        # health of the target: does the shooting help?
        if k["health"][i] < self.lastHealth.get(i, 1 << 20):
            self.lastHealth[i], self.vain[i] = k["health"][i], 0
        self.vain[i] += 1
        if self.vain[i] > (130 if self.a.god else 300 if d < 1500 else 200):
            self.ignore[i] = self.frame + (700 if self.a.god else 300)
            self.vain[i] = 0
            self.target = None
        barrel = [j for j in np.flatnonzero((k["kind"] == KIND["BARREL"]) & (k["state"] == SCENE)) if math.hypot(k["x"][j] - self.px, k["y"][j] - self.py) < 520]
        danger = None
        for j in barrel:
            bx, by = k["x"][j] - self.px, k["y"][j] - self.py
            bd = math.hypot(bx, by)
            if abs(wrap(math.atan2(by, bx) * 32768 / math.pi - self.yaw)) < math.atan2(75, bd) * 32768 / math.pi and bd < d + 100:
                danger = (bx / bd, by / bd)
        reach = d < 9000 if speed else d < 150 + k["radius"][i]
        if off < aim and reach and not self.swap and danger is None:
            if self.weapon in (0, 4, 6):
                buttons |= Z if self.frame % 4 < 2 else 0
            else:
                buttons |= Z
        if self.a.god:
            return vx, vy, look, buttons
        # sideways, and to or from the foe
        nx, ny = dx / d, dy / d
        melee = KINDS[k["kind"][i]] in ("CHARGER", "GHOST")
        want = 0
        if danger is not None:
            want = -1
        elif not speed:
            want = 1
        elif d < (620 if melee else 380):
            want = -1
        elif d > 1500:
            want = 0.7
        self.flip -= 1
        if self.flip <= 0:
            self.strafe, self.flip = -self.strafe, 18 + (self.frame * 7919 >> 3) % 22
        for s in (self.strafe, -self.strafe, 0):
            for w in (want, 0, -want):
                gx, gy = -ny * s * 0.9 + nx * w, nx * s * 0.9 + ny * w
                size = math.hypot(gx, gy)
                if size < 0.1:
                    continue
                gx, gy = gx / size, gy / size
                if self.now.walkable(self.px, self.py, self.px + gx * 190, self.py + gy * 190) and self.drop_ok(gx, gy):
                    if s != self.strafe and s:
                        self.strafe, self.flip = s, 24
                    return gx * 38, gy * 38, look, buttons
        return vx * 0.4, vy * 0.4, look, buttons

    def drop_ok(self, gx, gy):
        c = self.map.cell(self.px + gx * 190, self.py + gy * 190)
        return self.now.low[c] > self.pz - 80

    def choose_weapon(self, i):
        """the best that there are coins for"""
        d = math.hypot(self.mobs["x"][i] - self.px, self.mobs["y"][i] - self.py) if i is not None else 1000
        own = lambda w: self.owned >> w & 1
        if self.coins >= 40 and own(3):
            return 3
        if self.coins >= 30 and own(2) and d < 1300:
            return 2
        if own(5) and self.coins >= 30:
            return 5
        return 1 if self.coins > 0 else 7 if own(7) else 0

    # ---- one frame ----

    def word(self, vx, vy, look, buttons):
        q = 0 if look is None else min(max(wrap(look - self.yaw) / 0x4C0, -1), 1)
        x = unstick(-q)
        yaw = (self.yaw + q * 0x4C0) * math.pi / 32768
        grip = 0.22 if self.ground else 0.07
        ux, uy = (vx - self.vx * (1 - grip)) / grip / TOP_SPEED, (vy - self.vy * (1 - grip)) / grip / TOP_SPEED
        fx, fy = math.cos(yaw), math.sin(yaw)
        ahead, side = ux * fx + uy * fy, (ux * fy - uy * fx) / 0.9
        most = max(abs(ahead), abs(side), 1)
        ahead, side = ahead / most, side / most
        self.sigma += side
        if self.sigma > 0.5:
            buttons |= C_RIGHT
            self.sigma -= 1
        elif self.sigma < -0.5:
            buttons |= C_LEFT
            self.sigma += 1
        self.sigma = min(max(self.sigma, -1), 1)
        return buttons << 16 | (x & 255) << 8 | unstick(ahead) & 255

    def think(self):
        self.observe()
        self.lineSpecial = self.line_specials() if self.frame % 8 == 0 else self.lineSpecial
        if self.dead:
            return (A << 16) if self.dead > 75 and self.frame % 8 < 3 else 0
        if self.game("exit"):
            return 0
        if self.a.god:
            self.god()
        if self.frame < self.nap:
            return 0
        if self.frame >= self.replanAt or self.path is None:
            old = self.goal
            if self.ground or self.path is None:
                try:
                    if not self.plan():
                        return None
                    self.pause = 0
                except Later:
                    self.pause += 1
                    self.path, self.goal, self.closure, self.replanAt = None, None, None, self.frame + 30
                    self.nap = self.frame + 30
                    return 0
                if self.goal != old or self.replanAt == 0:
                    self.waited, self.side, self.gap = 0, None, 1e9
                self.replanAt = self.frame + 150
        self.must = False
        vx, vy, look = self.follow()
        self.lean = None
        done, at = self.finish()
        if self.lean:  # the thing lies on a ledge or behind an edge: close to it
            vx, vy = self.go(*self.lean, 20)
        if done:
            self.replanAt, self.again = 0, True
        if at is not None:
            look = at
        buttons = self.press
        self.target = self.fight()
        busy = self.press & B or self.frame - self.lastUse < 3
        if self.must:  # something to use is right here
            self.patience += 1
            busy = busy or (self.patience < 60 or self.patience % 240 > 90 if self.a.god else self.patience > 120 and self.patience % 240 > 120)
        else:
            self.patience = 0
        if self.target is not None and not busy:
            vx, vy, look, more = self.fight_moves(self.target, vx, vy)
            buttons |= more
        want = self.choose_weapon(self.target)
        if self.nextWeapon != want and self.owned >> want & 1 and self.frame % 6 == 0 and not self.swap:
            buttons |= C_UP
        vx, vy, buttons = self.unstick_self(vx, vy, buttons)
        return self.word(vx, vy, look, buttons)

    def carry(self):
        """TEST SHORTCUT: 20 seconds in one place, and it is put down a bit further along its way. For maps that it walks badly in"""
        x, y, since = self.rest
        if math.hypot(self.px - x, self.py - y) > 300 or self.path is None:
            self.rest = self.px, self.py, self.frame
        elif self.frame - since > 600:
            end = len(self.path) - 1
            for n in range(min(self.at + 12, end), end + 1):
                k = int(self.map.sector[self.path[n]])
                if self.ceil[k] - self.floor[k] >= HEIGHT and math.hypot(self.wayX[n] - self.px, self.wayY[n] - self.py) > 200 or n == end:
                    break
            to = float(self.wayX[n]), float(self.wayY[n]), float(self.floor[k]) + 8
            self.say(f"CARRIED {len(self.carried) + 1} from {self.px:.0f},{self.py:.0f},{self.pz:.0f} to {to[0]:.0f},{to[1]:.0f},{to[2]:.0f}, step {self.at} to {n} of {end}, goal {self.goal}, there: {self.describe(self.why(self.at))[:300]}")
            self.carried.append((self.px, self.py))
            for o, v in zip((0, 4, 8), to):
                self.g.write("player", o, v)
            self.rest, self.replanAt, self.again, self.hopeless, self.waiting = (*to[:2], self.frame), 0, True, 0, 0
            self.stuckAt.clear()

    def god(self):
        S, O = self.g.S["player"], self.g.O
        s = int(self.map.sector_at([self.px], [self.py])[0])
        if self.sectorSpecial[s] != 11:
            self.g.poke16(S + O["Player.health"], 199)
            self.g.poke16(S + O["Player.armor"], 200)
        self.g.poke16(S + O["Player.coins"], 200)
        self.wrote += 1

    def unstick_self(self, vx, vy, buttons):
        """notices when nothing moves although it should"""
        want = math.hypot(vx, vy) > 15 and self.target is None and self.waiting == 0
        self.history.append((self.px, self.py, want))
        if self.escape > 0:
            self.escape -= 1
            a = self.escapeAngle
            if self.escape == 12:
                buttons |= A
            return math.cos(a) * 40, math.sin(a) * 40, buttons
        if len(self.history) == 90 and sum(h[2] for h in self.history) > 80:
            x, y = zip(*((h[0], h[1]) for h in self.history))
            if max(x) - min(x) < 70 and max(y) - min(y) < 70:
                self.history.clear()
                self.stuck += 1
                self.hopeless += 0.3
                near = [KINDS[self.mobs["kind"][i]] for i in np.flatnonzero((self.mobs["state"] >= SCENE) & (self.mobs["state"] <= HURT)) if math.hypot(self.mobs["x"][i] - self.px, self.mobs["y"][i] - self.py) < 160]
                wall = (self.wall - self.map.at) // self.g.O["Line"] if self.wall else None
                self.say(f"STUCK {self.stuck} at {self.px:.0f},{self.py:.0f},{self.pz:.0f} wall {wall} near {near} goal {self.goal}")
                here = sum(math.hypot(x - self.px, y - self.py) < 150 for x, y in self.stuckAt)
                self.stuckAt.append((self.px, self.py))
                if here < 3:
                    self.escape, self.escapeAngle = 25, math.atan2(vy, vx) + (2.2, -2.2, 3.1)[here]
                else:  # not this way
                    k = self.path[self.at:self.at + 6]
                    self.banned[("cells", tuple(int(c) for c in k))] = []
                    self.closure = None
                self.replanAt = 0
        return vx, vy, buttons

    def play(self, number, name, skill, count):
        self.level = name
        if self.a.resume:
            self.e.load(BUILD / f"{self.a.name}_{name}.state")
            self.e.fast()
            self.g.words = json.loads((BUILD / f"{self.a.name}_{name}.words").read_text())
        else:
            self.choose(number, skill, count)
        return self.level_run()

    def go_on(self, names):
        """the tally is there: on to the next level like a person, with A. -> its name, None after the last one"""
        for _ in range(100):
            self.g.tick(0)
        self.tap(buttons=A)
        for _ in range(200):
            if self.game("state") == 3:  # the end of an episode
                if self.level == "E4M8":
                    return None
                for _ in range(70):
                    self.g.tick(0)
                self.tap(buttons=A)
            if self.game("state") == 1 and not self.game("leave") and 2 <= self.game("time") < 9:  # not the last frame before the new level is there
                break
            self.g.tick(0)
        else:
            raise RuntimeError("the next level did not begin")
        self.level, self.frame, self.restarted, self.last = names[self.game("number")], 0, False, 0
        self.e.finish_picture(), self.e.save(BUILD / f"{self.a.name}_{self.level}.state")  # --resume goes on here
        (BUILD / f"{self.a.name}_{self.level}.words").write_text(json.dumps(self.g.words))
        return self.level

    def level_run(self):
        m = None
        self.begin()
        self.rest, self.carried, self.pause, self.nap = (1e9, 0, 0), [], 0, 0
        self.lineSpecial, m = self.line_specials(), self.map
        t0, result, self.wasDead = time.time(), None, 0
        while result is None:
            state, exit_ = self.game("state") & 0xFF, self.game("exit")
            if state == 2:
                result = "finished"
                break
            if state != 1 or self.game("time") < 2:
                self.g.tick(0)
                if self.game("state") == 1 and self.game("time") >= 1 and not self.game("leave"):
                    if state != 1 or self.restarted:
                        pass
                if self.game("state") == 1 and self.game("leave") == 0 and self.game("time") < 6 and self.game("time") >= 2:
                    self.begin()
                    self.lineSpecial = self.line_specials()
                    self.restarted = False
                continue
            w = self.think()
            if w is None:
                result = "no way"
                break
            died, self.wasDead = self.dead and not self.wasDead, self.dead  # not "== 1": on a damage floor the game counts to 2 in the same frame
            if died:
                self.deaths += 1
                self.say(f"DIED at {self.px:.0f},{self.py:.0f}")
                if self.deaths > self.a.lives:
                    result = "died"
                    break
            if self.a.carry:
                self.carry()
            self.g.tick(w)
            self.frame += 1
            if self.a.trace and self.frame % self.a.trace == 0 and self.path is not None:
                print(f"    {self.frame} at {self.px:.0f},{self.py:.0f},{self.pz:.0f} sector {m.sector[m.cell(self.px, self.py)]} goal {self.goal} step {self.at}/{len(self.path)} next {(int(self.path[min(self.at + 1, len(self.path) - 1)]) and [int(v) for v in m.middle(self.path[min(self.at + 12, len(self.path) - 1)])])} hops {[(int(k), v[2]) for k, v in self.hop.items() if k >= self.at][:3]} waiting {self.waiting} foe {self.target} fired {self.goal[0] == 'line' and self.fired[self.goal[1]]} word {w:08x}", flush=True)
            if self.a.shots and self.frame % self.a.shots == 0:
                self.shot(f"{self.frame:05}")
            if self.frame > self.a.frames:
                result = "out of time"
            if self.hopeless > 5:
                result = "stuck"
            self.restarted = True
        self.seconds = time.time() - t0
        return result

    def shot(self, tag):
        f = BUILD / f"{self.a.name}_{self.level}_{tag}.png"
        self.e.shot(f)
        self.shots.append(str(f))

    def draw(self, path):
        """a picture of the plan: walls, what can be reached now (green) and in the end (blue), items, the way"""
        m = self.map
        a = np.zeros((m.n, 3), np.uint8)
        a[:] = 20
        if getattr(self, "dAll", None) is not None:
            a[~self.all.solid] = (70, 40, 40)
            a[self.dAll < FAR] = (50, 70, 150)
        a[~self.now.solid & (self.d0 >= FAR) & (a[:, 2] < 100)] = (70, 40, 40)
        a[self.d0 < FAR] = (40, 120, 60)
        t = np.linspace(0, 1, 400)
        for i in range(m.nLines):
            n = int(m.length[i] / 12) + 2
            t = np.linspace(0, 1, n)
            c = m.cells(m.x[i] + m.dx[i] * t, m.y[i] + m.dy[i] * t)
            a[c] = (255, 60, 255) if self.lineSpecial[i] else (230, 230, 230) if m.blocks[i] else np.maximum(a[c], (110, 110, 60))
        if self.path is not None:
            a[self.path] = (255, 220, 0)
        for i, name, x, y, z in self.items():
            a[m.cell(x, y)] = (0, 255, 255)
        c = m.cell(self.px, self.py)
        for d in (0, 1, -1, m.w, -m.w):
            a[c + d] = (255, 0, 0)
        a = a.reshape(m.h, m.w, 3)[::-1]
        png.write(path, np.repeat(np.repeat(a, 3, 0), 3, 1))


def end_state(g):
    """numbers that show whether two runs were the same"""
    O, S = g.O, g.S
    get = lambda f: g.e.u32(S["game"] + O["Game." + f])
    p = S["player"]
    return dict(state=get("state"), number=get("number"), time=get("time"), exit=get("exit"), foesDone=get("foesDone"), itemsDone=get("itemsDone"), secretsDone=get("secretsDone"),
                x=round(g.e.f32(p), 3), y=round(g.e.f32(p + 4), 3), health=g.e.s16(p + O["Player.health"]), coins=g.e.s16(p + O["Player.coins"]))


def replay(a):
    r = json.loads(pathlib.Path(a.replay).read_text())
    g = Game()
    assert g.e.info["payload_sha1"] == r["payload_sha1"], "this recording belongs to another build of the game"
    words = [int(w, 16) for w in r["words"]]
    g.inputs(words + [0] * 5)
    n, shots = 0, []
    while int(g.e.polls - g.first) < len(words):
        g.step()
        n += 1
        if a.shots and n % a.shots == 0:
            shots.append(str(BUILD / f"{a.name}_replay_{n:05}.png"))
            g.e.shot(shots[-1])
    got = end_state(g)
    print("recorded:", r["end"])
    print("replayed:", got)
    print("THE SAME" if got == r["end"] else "DIFFERENT", f"after {len(words)} words, {n} game frames")
    return got == r["end"]


def many(a, names):
    """several levels, a process for each"""
    import subprocess
    todo, running, rows = list(names), {}, {}
    folder = BUILD / a.name
    folder.mkdir(parents=True, exist_ok=True)
    while todo or running:
        while todo and len(running) < a.jobs:
            x = todo.pop(0)
            args = [sys.executable, __file__, x, "--skill", str(a.skill), "--frames", str(a.frames), "--lives", str(a.lives), "--name", f"{a.name}/{a.name}", "--report", str(folder / f"{x}.json")] + ["--god"] * a.god + ["--carry"] * a.carry + ["--secret"] * a.secret
            (folder / f"{x}.json").unlink(missing_ok=True)
            running[x] = subprocess.Popen(args, stdout=open(folder / f"{x}.txt", "w", encoding="utf-8"), stderr=subprocess.STDOUT)
            if len(rows) == 0 and len(running) == 1 and not list(BUILD.glob("bot_*.state")):
                time.sleep(15)  # the first one makes the state after the load
        time.sleep(0.5)
        for x, r in list(running.items()):
            if r.poll() is not None:
                del running[x]
                f = folder / f"{x}.json"
                rows[x] = json.loads(f.read_text()) if f.exists() else None
                last = (folder / f"{x}.txt").read_text(encoding="utf-8").strip().splitlines()
                print(next((v for v in last[::-1] if v.startswith(x + ":")), f"{x}: BROKE: " + " | ".join(last[-3:])), flush=True)
    print(f"{sum(bool(r) and r['result'] == 'finished' for r in rows.values())} of {len(rows)} finished")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("level", nargs="?"), p.add_argument("--skill", type=int, default=1), p.add_argument("--god", action="store_true"), p.add_argument("--carry", action="store_true", help="a test shortcut like --god: where it is stuck it is put down further along its way"), p.add_argument("--record"), p.add_argument("--replay")
    p.add_argument("--shots", type=int, default=0, help="a picture every N frames"), p.add_argument("--trace", type=int, default=0, help="tells every N frames what it is doing"), p.add_argument("--name", default="bot"), p.add_argument("--frames", type=int, default=18000, help="gives up after so many"), p.add_argument("--quiet", action="store_true")
    p.add_argument("--lives", type=int, default=0, help="deaths that are allowed"), p.add_argument("--secret", action="store_true", help="prefers the secret exit"), p.add_argument("--look", action="store_true"), p.add_argument("--report"), p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--resume", action="store_true", help="begins where a run with --on and the same --name came into this level")
    p.add_argument("--on", type=int, default=0, help="goes on for so many levels more, through the tally like a person")
    a = p.parse_args()
    if a.replay:
        sys.exit(not replay(a))
    names = levels.Wad().levels()
    if a.level == "all" or "," in a.level:
        return many(a, names if a.level == "all" else a.level.split(","))
    g = Game()
    built = g.e.info["levels"]
    r = Robot(g, a)
    r.restarted = False
    if a.look:
        r.level = a.level
        r.choose(built.index(a.level), a.skill, len(built))
        r.begin()
        r.lineSpecial = r.line_specials()
        ok = r.plan()
        out = r.unreachable()
        r.draw(BUILD / f"{a.name}_{a.level}_plan.png")
        print(f"{a.level}: {'exit can be reached' if r.exits(*r.stage(r.world())[:2]) else 'NO EXIT'}, first goal {r.goal}, out of reach: {out or 'nothing'}, {BUILD / f'{a.name}_{a.level}_plan.png'}")
        return
    print(a.level, "skill", a.skill, "GOD MODE (writes to memory, only a test)" if a.god else "", flush=True)
    result, total = r.play(built.index(a.level), a.level, a.skill, len(built)), 0
    for _ in range(a.on):
        total += r.frame
        if result != "finished":
            break
        end = end_state(g)
        print(f"{r.level}: finished, {r.frame} game frames, {r.deaths} deaths so far, foes {end['foesDone']}/{r.game('foes')}, items {end['itemsDone']}/{r.game('items')}, secrets {end['secretsDone']}/{r.game('secrets')}, health {end['health']}, coins {end['coins']}, {len(g.words)} words", flush=True)
        if not r.go_on(built):
            break
        a.level = r.level
        result = r.level_run()
    if result == "finished":
        for _ in range(60):  # the tally, for the eyes
            g.tick(0)
    else:
        r.shot("end")
        r.draw(BUILD / f"{a.name}_{a.level}_map.png")
    end = end_state(g)
    print(f"{a.level}: {result}, {r.frame} game frames ({r.frame / 30:.0f} s), {r.deaths} deaths, foes {end['foesDone']}/{r.game('foes')}, items {end['itemsDone']}/{r.game('items')}, secrets {end['secretsDone']}/{r.game('secrets')}, "
          f"health {end['health']}, coins {end['coins']}, {r.stuck} times stuck, {len(r.carried)} times carried, {r.seconds:.0f} s of work" + (f", {r.wrote} frames with god writes" if r.wrote else ""), flush=True)
    if a.record:
        assert not r.wrote, "a run with --god cannot be recorded: it writes to memory"
        pathlib.Path(a.record).write_text(json.dumps(dict(level=a.level, skill=a.skill, payload_sha1=g.e.info["payload_sha1"], result=result, end=end, words=[f"{w:08x}" for w in g.record()])))
        print("recorded", len(g.record()), "words in", a.record)
    if a.report:
        pathlib.Path(a.report).write_text(json.dumps(dict(level=a.level, skill=a.skill, god=a.god, result=result, frames=r.frame, end=end, stuck=r.stuck, deaths=r.deaths, events=r.events, x=r.px, y=r.py, z=r.pz)))
    sys.exit(result != "finished")


if __name__ == "__main__":
    main()
