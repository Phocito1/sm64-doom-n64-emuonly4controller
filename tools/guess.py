"""A tile of Mario 64 for a wall texture or flat that tools/tiles.json does not know: by its name if that says what it is, else the tile with the nearest colour. Pure Python."""
import re
import struct

GENERAL = [*range(15, 20), *range(21, 69), 71, 73, 74, 75, 76, *range(80, 89)]  # tiles that say nothing: no doors, switches, faces, liquids or grids
DOORS, LAMPS, GRIDS = range(7, 12), (59, 67, 68, 71), (77, 78, 79)
# name of the texture -> tile
NAMES = ((r"SW1", 0), (r"SW2", 1), (r"BFALL|BLOOD", 92), (r"WFALL|WATER", 91), (r"SFALL|SLIME0|NUKE|NUKAGE", 90), (r"LAVA|FIRE", 72))


class Guess:
    def __init__(self, wad, tiles):
        self.wad, self.tiles, self.known = wad, tiles, {}
        self.colors = list(struct.iter_unpack("3B", wad.lumps[wad.index["PLAYPAL"]][1][:768]))
        self.walls = {}
        names = wad.lumps[wad.index["PNAMES"]][1]
        self.patches = [n.split(b"\0")[0].decode("latin-1").upper() for n, in struct.iter_unpack("8s", names[4:4 + 8 * struct.unpack("<i", names[:4])[0]])]
        for lump in ("TEXTURE2", "TEXTURE1"):
            if lump in wad.index:
                d = wad.lumps[wad.index[lump]][1]
                for o, in struct.iter_unpack("<i", d[4:4 + 4 * struct.unpack("<i", d[:4])[0]]):
                    self.walls[d[o:o + 8].split(b"\0")[0].decode("latin-1").upper()] = d, o

    def picture(self, name):
        """-> {place: colour number}, number of places"""
        if name in self.walls:
            d, o = self.walls[name]
            w, h, _, n = struct.unpack("<hhih", d[o + 12:o + 22])
            out = {}
            for k in range(n):
                x0, y0, p, _, _ = struct.unpack("<5h", d[o + 22 + 10 * k:o + 32 + 10 * k])
                q = self.wad.lumps[self.wad.index[self.patches[p]]][1] if self.patches[p] in self.wad.index else b"\0" * 8
                for x in range(struct.unpack("<h", q[:2])[0]):
                    at = struct.unpack("<i", q[8 + 4 * x:12 + 4 * x])[0]
                    while q[at] != 255:
                        for y in range(q[at + 1]):
                            if 0 <= x0 + x < w and 0 <= y0 + q[at] + y < h:
                                out[x0 + x, y0 + q[at] + y] = q[at + 3 + y]
                        at += q[at + 1] + 4
            return out, w * h
        d = self.wad.lumps[self.wad.index[name]][1] if name in self.wad.index else b""
        return dict(enumerate(d[:4096])), 4096

    def __call__(self, name):
        """-> (tile, units of the map per repeat)"""
        if name not in self.known:
            seen, size = self.picture(name)
            color = [sum(self.colors[c][k] for c in seen.values()) / len(seen) for k in range(3)] if seen else [128] * 3
            fixed = [t for pattern, t in NAMES if re.match(pattern, name)]
            choice = fixed[:1] or (GRIDS if len(seen) < .9 * size else DOORS if "DOOR" in name else LAMPS if "LITE" in name else GENERAL)
            # brightness counts less than the kind of colour: the light of the room changes it anyway
            def far(t):
                a, b = color, self.tiles[t]["color"]
                la, lb = sum(a) / 3, sum(b) / 3
                return (la - lb) ** 2 * .7 + sum((x - la - y + lb) ** 2 for x, y in zip(a, b))
            t = min(choice, key=far)
            self.known[name] = t, 32 if name[3:] == "EXIT" else 64
        return self.known[name]
