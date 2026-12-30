"""Turns the levels of the user's DOOM.WAD into the compact level format of our game (struct Packed... in src/level.h).

2D coordinates: x east, y north, centred, in Mario units (3 per Doom unit). Everything is big-endian 16-bit data, sorted by kind.
"""
import bisect
import math
import os
import pathlib
import re
import struct


S = 3  # Mario units per Doom unit
SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
SKY = 0xFE  # floor or ceiling tile that is not drawn
NONE = 0xFF
MOST = 16  # points of a polygon, the size of the vertex buffer of the graphics chip
# Pits that nobody gets out of again, also not in the original: a jump goes higher there. level, sector -> our special (level.h), 20 burns like before, 21 does not
PITS = {("E1M3", 39): 20, ("E1M3", 46): 20, ("E4M7", 172): 21, ("E4M7", 174): 21}
RIM = {("E4M9", i) for i in range(1227, 1232)}  # lines round a pool without a way out: only our jump gets over them, so they block
LIT = {("E1M8", 66): 60}  # the last room of the first episode was black, and so is one of the foes in it


class Wad:
    def __init__(self, path=None):
        if not path:
            import config
            path = os.environ.get("COIN_WAD") or config.get("wad")  # COIN_WAD: for tests of an input file from another WAD
        d = pathlib.Path(path).read_bytes()
        if d[:4] not in (b"IWAD", b"PWAD"):
            raise SystemExit("This is not a WAD file.")
        n, at = struct.unpack("<ii", d[4:12])
        self.lumps = []
        for i in range(n):
            o, s, name = struct.unpack("<ii8s", d[at + 16 * i:at + 16 * i + 16])
            self.lumps.append((name.split(b"\0")[0].decode("latin-1").upper(), d[o:o + s]))
        self.index = {name: i for i, (name, _) in enumerate(self.lumps)}
        self.free = "FREEDOOM" in self.index  # its maps have the names of the original ones, but nothing that is said here about single places in those is true for them

    def level(self, name):
        i = self.index[name]
        return {self.lumps[i + k][0]: self.lumps[i + k][1] for k in range(1, 11)}

    def texture_height(self, name):
        for lump in ("TEXTURE1", "TEXTURE2"):
            d = self.lumps[self.index[lump]][1] if lump in self.index else b"\0\0\0\0"
            for i in range(struct.unpack("<i", d[:4])[0]):
                o = struct.unpack("<i", d[4 + 4 * i:8 + 4 * i])[0]
                if name8(d[o:o + 8]) == name:
                    return struct.unpack("<h", d[o + 14:o + 16])[0]
        return 64

    def levels(self):
        """COIN_EPISODE=2: only that episode, for WADs that are too large for the memory in one piece"""
        return [x for x, _ in self.lumps if re.fullmatch(rf"E{os.environ.get('COIN_EPISODE') or '[1-4]'}M[1-9]", x)]


def name8(b): return b.split(b"\0")[0].decode("latin-1").upper()


def clip(p, x, y, dx, dy, tag):
    """the part of the convex polygon p on the right of a line. p: list of [x, y]"""
    out, n = [], len(p)
    side = [(q[0] - x) * dy - (q[1] - y) * dx for q in p]
    size = (dx * dx + dy * dy) ** 0.5
    side = [0 if abs(s) < 0.02 * size else s for s in side]
    for i in range(n):
        a, b, sa, sb = p[i], p[(i + 1) % n], side[i], side[(i + 1) % n]
        if sa >= 0:
            out.append(a)
        if sa * sb < 0:
            t = sa / (sa - sb)
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def polygons(vertices, segs, subsectors, nodes):
    """one convex polygon per subsector, clockwise seen from above like Doom's lines"""
    lo, hi = [min(v[k] for v in vertices) - 64 for k in (0, 1)], [max(v[k] for v in vertices) + 64 for k in (0, 1)]
    out = [None] * len(subsectors)
    todo = [(len(nodes) - 1, [(lo[0], lo[1]), (lo[0], hi[1]), (hi[0], hi[1]), (hi[0], lo[1])])]
    if not len(nodes):
        todo = [(0x8000, todo[0][1])]
    while todo:
        n, p = todo.pop()
        if n & 0x8000:
            count, first = subsectors[n & 0x7FFF]
            for s in segs[first:first + count]:
                a, b = vertices[s[0]], vertices[s[1]]
                if p and a != b:
                    p = clip(p, a[0], a[1], b[0] - a[0], b[1] - a[1], 0)
            out[n & 0x7FFF] = p
        else:
            x, y, dx, dy, *_, right, left = nodes[n]
            todo += [(right, clip(p, x, y, dx, dy, 0)), (left, clip(p, x, y, -dx, -dy, 0))]
    return out


def tidy(p):
    """rounded to Mario units, without double points"""
    q = [(math.floor(x * S + 0.5), math.floor(y * S + 0.5)) for x, y in p]
    q = [v for i, v in enumerate(q) if v != q[i - 1]]
    return q if len(q) > 2 else []


def join(polys, extra):
    """adds the corners of the neighbours to every edge they touch, so that no gaps appear between polygons"""
    points = sorted({v for p in polys for v in p} | set(extra))
    out = []
    for p in polys:
        q, marks = [], []
        for i, a in enumerate(p):
            b = p[(i + 1) % len(p)]
            dx, dy = b[0] - a[0], b[1] - a[1]
            size, hit = float(dx * dx + dy * dy) ** 0.5, []
            low, high = min(a[1], b[1]) - 2, max(a[1], b[1]) + 2
            for v in points[bisect.bisect_left(points, (min(a[0], b[0]) - 2,)):bisect.bisect_left(points, (max(a[0], b[0]) + 3,))]:
                if low <= v[1] <= high:
                    rx, ry = v[0] - a[0], v[1] - a[1]
                    along = (rx * dx + ry * dy) / size
                    if 0.5 < along < size - 0.5 and abs(rx * dy - ry * dx) / size < 1.0:
                        hit.append((along, v))
            q.append(a), marks.append(False)
            for _, v in sorted(hit, key=lambda h: h[0]):
                q.append(v), marks.append(True)
        while len(q) > MOST:  # give up joints that do the least
            k = next((i for i, m in enumerate(marks) if m), None)
            if k is None:  # so many real corners: the one that changes the shape least
                k = min(range(len(q)), key=lambda i: abs((q[i][0] - q[i - 1][0]) * (q[(i + 1) % len(q)][1] - q[i - 1][1]) - (q[i][1] - q[i - 1][1]) * (q[(i + 1) % len(q)][0] - q[i - 1][0])))
            del q[k], marks[k]
        if q:  # the fan starts at a corner without joints next to it, if there is one
            n = len(q)
            k = next((i for i in range(n) if not marks[i] and not marks[i - 1] and not marks[(i + 1) % n]), next(i for i in range(n) if not marks[i]))
            q = q[k:] + q[:k]
        out.append(q)
    return out


# Our two own weapons (their numbers are in src/things.h) are in none of the levels. In every episode each lies in two places: in sight of the usual way, and later
# once more for whoever missed it, mostly in a secret. All places: at least 38 units from walls, on floors that neither move nor hurt.
RED, GLOVES = 9001, 9002
AMMO = (2007, 2008, 2010, 2046, 2047, 2048, 2049)
OURS = {
    "E1M2": (-448, 368, GLOVES), "E1M4": (1056, 816, RED), "E1M6": (-800, -1936, RED), "E1M7": (640, -1408, GLOVES),
    "E2M2": (1312, 2272, GLOVES), "E2M4": (-608, -992, RED), "E2M5": (-1152, 2204, GLOVES), "E2M7": (256, 1408, RED),
    "E3M2": (368, 1616, RED), "E3M3": (-1088, -704, GLOVES), "E3M5": (-1424, -960, GLOVES), "E3M7": (-784, -944, RED),
    "E4M1": (-304, 208, RED), "E4M3": (-224, 1056, GLOVES), "E4M4": (-1124, -1192, GLOVES), "E4M6": (180, 1036, RED),
}


def place(name, things):
    """Our weapon for a map that we do not know: where ammunition lies, the nearest to the start that is not right there"""
    if name not in OURS:
        return None
    x0, y0 = next(t[:2] for t in things if t[3] == 1)
    good = [t for t in things if t[3] in AMMO and t[4] & 7 == 7 and not t[4] & 16 and math.hypot(t[0] - x0, t[1] - y0) > 400]
    if not good:
        return None
    best = min(good, key=lambda t: math.hypot(t[0] - x0, t[1] - y0))
    things.remove(best)
    return *best[:2], OURS[name][2]


def kinds():
    """Doom's number of a thing -> our number, from the table in src/things.h"""
    names = re.findall(r"^\s*THING\((\w+),([^,)]*)", (SRC / "things.h").read_text(), re.M)
    return {int(d): i for i, (_, ds) in enumerate(names) for d in ds.split()}


def switches():
    """the numbers of the line specials that are pressed or shot, or that end the level: from the table in src/world.c"""
    text = (SRC / "world.c").read_text()
    text = text[text.index("specials[142]"):]
    rows = re.findall(r"\[(\d+)\] = \{ ([^,}]*), (\w+)", text[:text.index("\n};")])
    assert len(rows) > 100
    return {int(n) for n, how, what in rows if "USE" in how or "SHOOT" in how or what.startswith("EXIT")}


def convert(wad, name, tileset):
    """-> level as bytes, dict with facts. tileset: pack.Set, collects the tiles that the level uses"""
    L = wad.level(name)
    here = "" if wad.free else name  # for the tables of single places above
    rec = lambda lump, fmt: [struct.unpack("<" + fmt, L[lump][o:o + struct.calcsize("<" + fmt)]) for o in range(0, len(L[lump]), struct.calcsize("<" + fmt))]
    vertices = rec("VERTEXES", "hh")
    lines, sides, sectors = rec("LINEDEFS", "HHHHHHH"), rec("SIDEDEFS", "hh8s8s8sH"), rec("SECTORS", "hh8s8shhh")
    segs, subs, nodes, things = rec("SEGS", "HHhHhh"), rec("SSECTORS", "HH"), rec("NODES", "hhhhhhhhhhhhHH"), rec("THINGS", "hhhHH")
    used = sorted({v for l in lines for v in l[:2]} | {v for s in segs for v in s[:2]})
    edge = [[f(vertices[i][k] for i in used) for k in (0, 1)] for f in (min, max)]
    c = [(a + b) // 2 for a, b in zip(*edge)]
    vertices = [(x - c[0], y - c[1]) for x, y in vertices]
    nodes = [(n[0] - c[0], n[1] - c[1], *n[2:]) for n in nodes]
    corner = [(x * S, y * S) for x, y in vertices]
    polys = join([tidy(p) for p in polygons(vertices, segs, subs, nodes)], [corner[i] for i in used])

    number, points = {}, []

    def vertex(v):
        if v not in number:
            number[v] = len(points)
            points.append(v)
        return number[v]
    for i in used:
        vertex(corner[i])
    tags = {t: i for i, t in enumerate(sorted({l[4] for l in lines} | {s[6] for s in sectors} | {0}))}
    assert len(tags) < 256 and tags[0] == 0
    out_lines, out_sides = [], []
    low = {}  # height of the lowest texture under the lines round the sectors with a tag, for the two actions that rise by it
    for a, b, flags, special, tag, s0, s1 in lines:
        if special in (30, 96):
            around = [sides[s] for l in lines for s in l[5:7] if s != 0xFFFF and l[6] != 0xFFFF and any(sectors[sides[k][5]][6] == tag for k in l[5:7])]
            low[tag] = min((72 if name8(s[3]) == "-" else wad.texture_height(name8(s[3])) for s in around), default=64)  # no texture counts as number 0, which is 72 high: the maps were made for that
    for i, (a, b, flags, special, tag, s0, s1) in enumerate(lines):
        #   1 blocks everybody, 2 blocks monsters, 4 two sides, 8 upper unpegged, 16 lower unpegged, 32 secret, 64 blocks sound, 128 not on the map
        f = flags & 255 | ((here, i) in RIM)
        out_lines.append((vertex(corner[a]), vertex(corner[b]), s0, s1, f, special if special <= 141 else 0, tags[tag], low.get(tag, 0) // 8 if special in (30, 96) else 0))
    does = switches()
    works = {s for l in lines if l[3] in does for s in l[5:7]}
    ends = [(*vertices[l[0]], vertices[l[1]][0] - vertices[l[0]][0], vertices[l[1]][1] - vertices[l[0]][1]) for l in lines]  # x, y, dx, dy

    def pressed_through(i):
        """does somebody close in front of side i press a line behind it? The same way as use_line() in src/world.c"""
        for k, l in enumerate(lines):
            if i not in l[5:7]:
                continue
            x0, y0, w, h = ends[k]
            size = max(math.hypot(w, h), 1) * (1 if l[5] == i else -1)
            fx, fy = -h / size, w / size  # the way he looks: the front of a line is on its right
            for part in (.1, .3, .5, .7, .9):
                x, y, hit = x0 + w * part - fx * 17, y0 + h * part - fy * 17, []
                for j, (ax, ay, dx, dy) in enumerate(ends):
                    b = fx * dy - fy * dx
                    if abs(b) <= 0.001:
                        continue
                    side = (x - ax) * dy - (y - ay) * dx
                    t = -side / b
                    if 0 < t < 64 and 0 <= ((x + fx * t - ax) * dx + (y + fy * t - ay) * dy) / (dx * dx + dy * dy) <= 1:
                        hit.append((t, j, side))
                for _, j, side in sorted(hit):
                    if lines[j][3] in does:
                        if side > 0:
                            return True
                        break
                    if lines[j][6] == 0xFFFF:
                        break
        return False

    def face(i, t):
        """switches that are only there to look at would promise something here: bare or carved stone instead"""
        return t if i in works or not t.startswith(("SW1", "SW2")) or pressed_through(i) else "GSTLION" if t[3:] in ("LION", "GARG", "SATYR") else "STONE"
    for i, (x, y, top, bottom, middle, sector) in enumerate(sides):
        out_sides.append((sector, *(tileset.wall(face(i, name8(t))) for t in (top, middle, bottom)), x & 127, y & 127, 0))
    out_sectors = []
    for i, (floor, ceiling, ft, ct, light, special, tag) in enumerate(sectors):
        out_sectors.append((floor * S, ceiling * S, tileset.flat(name8(ft)), tileset.flat(name8(ct)), LIT.get((here, i), min(light, 255)), PITS.get((here, i), special & 255), tags[tag], 0))
    out_segs = []
    for a, b, _, line, side, offset in segs:
        out_segs.append((vertex(corner[a]), vertex(corner[b]), line | side << 15, offset * S))
    out_subs, fans = [], []
    for (count, first), p in zip(subs, polys):
        line, side = segs[first][3], segs[first][4]
        out_subs.append((sides[lines[line][5 + side]][5], first, count, len(p), len(fans)))
        fans += [vertex(v) for v in p]
    out_nodes = [(n[0] * S, n[1] * S, n[2] * S if abs(n[2]) * S < 32768 else n[2], n[3] * S if abs(n[3]) * S < 32768 else n[3], n[12], n[13]) for n in nodes]
    for i, n in enumerate(nodes):  # keep the direction when only one part would be too large
        if max(abs(n[2]), abs(n[3])) * S >= 32768:
            out_nodes[i] = (n[0] * S, n[1] * S, n[2], n[3], n[12], n[13])

    def at(x, y):
        n = len(nodes) - 1 if len(nodes) else 0x8000
        while not n & 0x8000:
            a = nodes[n]
            n = a[12] if (x - a[0]) * a[3] - (y - a[1]) * a[2] > 0 else a[13]
        return n & 0x7FFF

    def outside(x, y):
        """behind a solid wall, where nobody can go"""
        count, first = subs[at(x, y)]
        for s in segs[first:first + count]:
            (ax, ay), (bx, by) = vertices[s[0]], vertices[s[1]]
            if lines[s[3]][6] == 0xFFFF and (x - ax) * (by - ay) - (y - ay) * (bx - ax) < 0:
                return True
        return False
    role, out_things, unknown, lost, brutes = kinds(), [], set(), [], 0
    ours = OURS.get(here) or wad.free and place(name, things)
    for x, y, angle, kind, flags in things + ([(*ours[:2], 0, ours[2], 7)] if ours else []):
        if flags & 16 or kind in (2, 3, 4, 11):
            continue
        if kind not in role:
            unknown.add(kind)
            continue
        if outside(x - c[0], y - c[1]):
            lost.append((kind, x, y))
            continue
        if here == "E2M9" and kind == 3003:  # four brutes round the start are too much: every second one only on hard
            brutes += 1
            if brutes % 2 == 0:
                flags = flags & 8 | 4
        out_things.append(((x - c[0]) * S, (y - c[1]) * S, role[kind], angle // 45 & 7, flags & 15, 0))
    parts = [(points, "hh"), (out_lines, "HHHHBBBB"), (out_sides, "HBBBBBB"), (out_sectors, "hhBBBBBB"), (out_segs, "HHHh"), (out_subs, "HHBBH"), ([(f,) for f in fans], "H"), (out_nodes, "hhhhHH"), (out_things, "hhBBBB"), (tileset.finish(), "BBBBBBBB")]
    head, body, at = [], b"", 4 * 2 * len(parts)
    for rows, fmt in parts:
        head += [len(rows), at + len(body)]
        body += b"".join(struct.pack(">" + fmt, *r) for r in rows)
        body += bytes(-len(body) % 4)
    facts = dict(points=len(points), lines=len(lines), sectors=len(sectors), segs=len(segs), subsectors=len(subs), fans=len(fans), things=len(out_things), size=max(b - a for a, b in zip(*edge)),
                 boss_tag=tags.get(666, 0), unknown=sorted(unknown), lost=lost, empty=sum(not p for p in polys))
    return struct.pack(f">{len(head)}I", *head) + body, facts


if __name__ == "__main__":
    import pack
    w, total, packed = Wad(), 0, 0
    for x in w.levels():
        t = pack.Set()
        d, f = convert(w, x, t)
        z = len(pack.crush(d))
        total, packed = total + len(d), packed + z
        print(x, f"{len(d):7} {z:6}", len(t.used), "tiles", f)
    print(total, packed)
