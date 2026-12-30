"""Packs everything that is not code: the list of tiles, the levels, the songs. Layout: struct Pack in src/pack.h."""
import functools
import json
import lzma
import pathlib
import struct

import cast_c
import guess
import levels
import music
import ourtune

HERE = pathlib.Path(__file__).resolve().parent
TILES = json.loads((HERE / "tiles.json").read_text())
SKY_PICTURE = {"1": 0, "2": 1, "3": 2, "4": 3}
SCROLL = {"slime": 1, "water": 2, "blood": 1, "lava": 1}


@functools.cache
def usual(): return guess.Guess(levels.Wad(), TILES["tiles"])


class Set:
    """the materials that one level uses: a tile and how much of the map one repeat covers"""
    def __init__(self, other=None):
        """other: finds a tile for names that tiles.json does not have"""
        self.used, self.rows, self.pairs, self.other = {}, [], [], other

    def add(self, name, again=False):
        tile, units = TILES["map"].get(name) or (self.other or usual())(name)
        key = (tile, units, name[:3] if name[:3] in ("SW1", "SW2") else "")
        if key not in self.used:
            self.used[key] = len(self.rows)
            self.rows.append((tile, units // 8, 128, 128, 128, SCROLL.get(TILES["animated"].get(str(tile)), 0)))
            assert len(self.rows) < levels.SKY
        me = self.used[key]
        if name[:3] in ("SW1", "SW2") and not again:
            self.pairs.append((me, self.add("SW" + str(3 - int(name[2])) + name[3:], True)))
        return me

    def finish(self):
        rows = [[*r, i, 0] for i, r in enumerate(self.rows)]
        for a, b in self.pairs:
            rows[a][6], rows[b][6] = b, a
        return rows

    def wall(self, name): return levels.NONE if name in ("-", "") else self.add(name)
    def flat(self, name): return levels.SKY if name.startswith("F_SKY") else self.add(name)


def crush(d):
    """smallest raw LZMA stream; first byte: its settings"""
    best = None
    for lc, lp, pb in ((0, 0, 0), (0, 1, 1), (1, 1, 1), (2, 1, 1), (3, 0, 0), (0, 2, 2)):
        z = lzma.compress(d, lzma.FORMAT_RAW, filters=[{"id": lzma.FILTER_LZMA1, "dict_size": 1 << 20, "preset": 9 | lzma.PRESET_EXTREME, "lc": lc, "lp": lp, "pb": pb}])
        if not best or len(z) < len(best) - 1:
            best = bytes([lc + 9 * (lp + 5 * pb)]) + z
    return best


def aligned(d): return d + bytes(-len(d) % 8)


# The songs. Number 0 is the bank, 1 our own tune (title and first level), 2 the tally, 3 the end. The fourth episode has none of its own and borrows, as in the original.
FOURTH = {"E4M1": "E3M4", "E4M2": "E3M2", "E4M3": "E3M3", "E4M4": "E1M5", "E4M5": "E2M7", "E4M6": "E2M4", "E4M7": "E2M6", "E4M8": "E2M5", "E4M9": "E1M9"}


def songbook(names, theirs, bank):
    """-> [data], {level: number}"""
    ours = ourtune.song()
    book, number = [bank, ours, theirs.get("E2M3", ours), theirs.get("VICTOR", ours)], {}
    for x in names:
        d = book[1] if x == "E1M1" else theirs.get(x) or theirs.get(FOURTH.get(x, x), ours)
        if d not in book:
            book.append(d)
        number[x] = book.index(d)
    return book, number


def build(which, wad_file, rom_file, say=print, own_song=False):
    """-> the pack, so many bytes of it are needed for the title and the first level, names of the levels. The rest is in the order in which it is played"""
    wad = levels.Wad(wad_file)
    names = wad.levels() if which == "all" else which.split(",")
    bins = TILES["bins"]
    other = guess.Guess(wad, TILES["tiles"])
    tiles = b""
    for t in TILES["tiles"]:
        a, b = bins[t["bin"]]["rom"]
        tiles += struct.pack(">3I4B", a, b, t["offset"], t["width"], t["height"], bool(t["alpha"]), 0)
    say("the songs")
    book, number = songbook(names, {} if own_song else music.songs(wad_file, rom_file), music.bank(rom_file, True))
    songs = 4 * 4 + len(tiles) + 24 * len(names)
    head = songs + 8 * len(book)
    table, body, sets, place = b"", b"", cast_c.level_sets(), {}

    def put(d):
        nonlocal body
        at = head + len(body)
        body += aligned(crush(d))
        return at

    def song(n):
        assert len(book[n]) <= (0x2000 if n == 0 else 0x6000)  # BANK_ROOM and SONG_ROOM of src/song.c
        if n not in place:
            place[n] = put(book[n])
    for n in (0, 1):
        song(n)
    for i, x in enumerate(names):
        say(f"world {i + 1} of {len(names)}")
        m = Set(other)
        d, facts = levels.convert(wad, x, m)
        song(number[x])
        at = put(d)
        table += struct.pack(">8s2I4BI", x.encode(), at, len(d), sets[x], SKY_PICTURE[x[1]], facts["boss_tag"], number[x], head + len(body))
        if i == 0:
            first = head + len(body)
            song(2), song(3)
    index = b"".join(struct.pack(">2I", place[n], len(d)) for n, d in enumerate(book))
    return struct.pack(">4I", len(TILES["tiles"]), len(names), songs, len(book)) + tiles + table + index + body, first, names
