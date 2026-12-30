"""Which tile of Mario 64 stands for which wall texture or flat of Doom.

python tools/tiles.py make    TABLE -> tools/tiles.json
python tools/tiles.py check   compares tiles.json with the cartridge, the PNGs of the decompilation and DOOM.WAD
"""
import fnmatch
import json
import pathlib
import re
import struct
import sys

import numpy as np

import config
import png

HERE = pathlib.Path(__file__).resolve().parent
SM64 = config.get("decomp")
ROM = config.get("rom")
WAD = config.get("wad")

# tile, Doom units per repeat in x, Doom textures. The first row that fits wins, but a full name beats a pattern.
# Tile: <texture bin>/<offset>, <level>/<number>, <actor bin>/<actor>/<file>, segment2/<offset>
TABLE = """
common0/exclamation_box/wing_cap_box_front   64 SW1*
common0/exclamation_box/wing_cap_box_front   32 SW1EXIT
common0/exclamation_box/metal_cap_box_front  64 SW2*
common0/exclamation_box/metal_cap_box_front  32 SW2EXIT
common0/exclamation_box/vanish_cap_box_side  32 DOORBLU DOORBLU2
common0/exclamation_box/wing_cap_box_side    32 DOORRED DOORRED2
common0/exclamation_box/exclamation_box_side 64 DOORYEL DOORYEL2
common0/exclamation_box/metal_cap_box_side   32 EXITSIGN
common0/exclamation_box/metal_cap_box_side   64 EXITSTON
common1/door/polished_wooden_door            64 EXITDOOR
common1/door/metal_door                      64 BIGDOOR1 DOOR1 DOOR3 DOORHI ICKDOOR1
common1/door/rough_wooden_door               64 BIGDOOR5 BIGDOOR6
common1/door/bbh_door                        64 BIGDOOR7
ssl/11        64 BIGDOOR2 BIGDOOR3
ssl/10        64 BIGDOOR4
group1/heave_ho/heave-ho_platform            64 PLAT1
ssl/8         64 GRAYDANG *POIS*
machine/5800  32 DOORTRAK DOORSTOP AASTINKY

mountain/0000 64 GSTONE1
bitfs/2       64 GSTONE2 MARBLOD1
hmc/0         64 GSTFONT* GSTLION GSTGARG GSTSATYR STONGARG SP_DUDE* MARBFAC2 MARBFACE DEM1_1 DEM1_2 DEM1_3 DEM1_4
ttm/5         64 GSTVINE* BROVINE
snow/3800     64 BROVINE2 GRAYVINE
group1/thwomp/thwomp_face 64 MARBFAC3
snow/3000     64 MARBLE1
bits/0        64 MARBLE2
generic/1800  64 MARBLE3 DEM1_6
cave/6800     64 DEM1_5 FLOOR7_2
mountain/6800 64 SP_HOT1
generic/3000  64 SP_ROCK*
grass/9800    64 ASHWALL FLAT5_7 FLAT5_8
outside/0800  64 STONE GRAY7
lll/9         64 STONE2
water/7800   128 STONE3
outside/6800 128 FLAT8 FLOOR0_1 FLOOR0_2
generic/5000  64 FLAT1_1 FLAT1_2 MFLR8_3

lll/2         64 BROWN1 BLODRIP*
bbh/0         64 BROWN96 BROWN144 WOOD5
sky/4800      64 BROWNGRN
generic/A000  64 BROWNHUG BROWNWEL FLAT10 MFLR8_2
wdw/1         64 PIPE1 PIPE2 PIPE4 PIPE6 BROWNPIP
hmc/3         64 METAL
machine/2800  64 SUPPORT3
machine/6000  64 SUPPORT2
fire/1000     64 CEIL3_5 CEIL5_1 COMPSPAN
fire/5800     64 METAL1
inside/9000   64 SLADWALL SLADRIP* COMPOHSO
grass/5000    64 NUKEDGE1 NUKE24 NUKESLAD BLODGR*
machine/7000  64 STARTAN1 STARTAN2 CEIL3_*
machine/3000  64 STARTAN3 STARBR2
vcutm/3       64 STARG1 STARG2 STARG3
lll/28        64 STARGR* CRATE2 CRATOP1 GRAY4
lll/28        32 CRATINY
sky/2000      64 SHAWN2
outside/3000  64 SHAWN1 SHAWN3
sky/0800      64 GRAYTALL
outside/9000  64 GRAYBIG FLAT1 FLAT18 FLAT19 COMP01 FLOOR6_2 MFLR8_4
grass/4000    64 ICKWALL* MFLR8_1 GRAY1 GRAY2 GRAY5 FLOOR0_3
generic/4800  64 CEMENT*
common0/breakable_box/crazy_box_surface 64 CRATE1 CRATWIDE CRATOP2
wdw/0         32 CRATELIT
wdw/0         64 WOOD3 SKINLOW

spooky/2800   64 COMPTALL COMPUTE2 COMP2 COMPWERD COMPUTE3
sky/3000      64 COMPUTE1 COMPSTA* CONS1_* PLANET1
bowser_1/2    64 COMPBLUE LITEBLU* FLAT22
bowser_1/1    64 COMPTILE FLAT14 CEIL4_* FLOOR1_1
machine/3800  64 TEKWALL*
hmc/2         64 TEKWALL4 CEMENT4

common1/door/rough_wooden_door_overlay 64 WOOD1 CEIL1_1
jrb/2         64 WOOD4 WOODSKUL WOODGARG SLADSKUL
bbh/1         64 SP_FACE1 SKULWAL* FLAT5_6
fire/B000     32 STEP1 STEP2 STEP3 STEP5 STEP6 STEPTOP STEPLAD1
totwc/2       32 STEP4 LITE3 LITE4 LITE5
spooky/6800   64 LITE2 LITE96 LITEMET LITESTON CEIL1_2 CEIL1_3 FLAT2 FLAT17 CEIL3_4 CEIL3_6
group16/moneybag/moneybag_eyes 64 TLITE6_5 FLOOR1_7
group14/chain_chomp/chain_chomp_bright_shine 64 TLITE6_*

bowser_2/0    64 REDWALL1 LITERED ROCKRED* FLOOR6_1
pss/0         64 FIREWAL* LAVA* FIRELAV* FIREMAG*
snow/0800     64 FIREBLU*
fire/A800     64 SKIN2 REDWALL SKINBORD SKINSCAB SKINCUT
water/8800    64 SKINEDGE SKINFACE SKSNAKE* SFLR* SKSPINE*
cave/9800     64 SKINMET* SKINTEK* SKINSYMB FLOOR3_3

generic/8800  64 MIDGRATE MIDBRN1
generic/0000  64 BRNBIG* BRNSMAL*
ttm/2         64 MIDVINE*

spooky/A000   64 FLAT4 FLAT1_3 FLOOR5_1
grass/7800    64 FLOOR4_8
mountain/7000 64 FLAT5_1 FLAT5_2
inside/B000   64 FLAT20 FLAT3
sky/7800      64 FLAT23 FLAT9 FLOOR0_5 FLOOR0_6 FLOOR0_7
fire/2000     64 FLAT5_4
mountain/5000 64 FLOOR7_1 FLAT5_5 CEIL5_2
grass/1000    64 FLAT5 FLOOR5_2 FLOOR5_3 FLOOR5_4 FLOOR4_*
inside/5000   64 FLOOR1_6 FLAT5_3
common0/blue_coin_switch/blue_coin_switch_top 64 GATE*
bowser_3/1    64 NUKAGE*
segment2/11C58 64 FWATER*
segment2/13C58 64 BLOOD*
"""
SKY = {"SKY1": "ccm", "SKY2": "bbh", "SKY3": "bitfs", "SKY4": "bits"}
DOORS = "BIGDOOR* DOOR1 DOOR3 DOORHI ICKDOOR1 EXITDOOR".split()
FLOW = {"bowser_3/1": "slime", "segment2/11C58": "water", "segment2/13C58": "blood", "pss/0": "lava"}


def load(path=HERE / "tiles.json"):
    return json.loads(pathlib.Path(path).read_text())


class Set:
    """numbers the materials of one level: used[number] = [tile, scale]"""
    def __init__(self):
        self.map, self.used = load()["map"], []

    def flat(self, name):
        if name == "F_SKY1":
            return 0xFE
        if self.map[name] not in self.used:
            self.used.append(self.map[name])
        return self.used.index(self.map[name])

    def wall(self, name):
        return 0xFF if name in ("-", "") else self.flat(name)


def mio0(d):
    assert d[:4] == b"MIO0"
    size, pairs, raw = struct.unpack_from(">III", d, 4)
    out, bits = bytearray(), np.unpackbits(np.frombuffer(d, np.uint8, pairs - 16, 16))
    for b in bits:
        if len(out) >= size:
            break
        if b:
            out.append(d[raw])
            raw += 1
        else:
            v = d[pairs] << 8 | d[pairs + 1]
            pairs += 2
            for _ in range((v >> 12) + 3):
                out.append(out[-1 - (v & 0xFFF)])
    return bytes(out[:size])


def symbols():
    """-> {name: (ROM start, ROM end)} of every block of the cartridge"""
    at = {n: int(v, 16) for v, n in re.findall(r"(0x[0-9a-f]+)\s+_(\w+Rom(?:Start|End)) = ", (SM64 / "build/us/sm64.us.map").read_text())}
    return {n[:-len("SegmentRomStart")]: (v, at[n[:-5] + "End"]) for n, v in at.items() if n.endswith("SegmentRomStart")}


def source(key):
    """-> name of the block, PNG file"""
    where, *rest = key.split("/")
    if len(rest) == 2:
        (f,) = (SM64 / "actors" / rest[0]).glob(rest[1] + ".rgba16.png")
        return where + "_mio0", f
    if (SM64 / "levels" / where).is_dir():
        (f,) = (SM64 / "levels" / where).glob(rest[0] + ".rgba16.png")
        return where + "_segment_7", f
    (f,) = (SM64 / "textures" / where).glob(f"*.{rest[0]:0>5}.rgba16.png")
    return where + "_mio0", f


def texels(a):
    a = a.astype(int)
    return (a[..., 0] >> 3 << 11 | a[..., 1] >> 3 << 6 | a[..., 2] >> 3 << 1 | a[..., 3] >> 7).astype(">u2").tobytes()


def doom_names():
    """-> wall textures, flats"""
    d = WAD.read_bytes()
    n, at = struct.unpack_from("<4xII", d)
    lumps = [(s.rstrip(b"\0").decode("latin1").upper(), p, k) for p, k, s in struct.iter_unpack("<II8s", d[at:at + 16 * n])]
    walls, flats, on = [], [], False
    for name, p, k in lumps:
        if name in ("TEXTURE1", "TEXTURE2"):
            for i in struct.unpack_from(f"<{struct.unpack_from('<I', d, p)[0]}I", d, p + 4):
                walls.append(d[p + i:p + i + 8].split(b"\0")[0].decode().upper())
        on = name == "F_START" or on and name != "F_END"
        if on and k == 4096:
            flats.append(name)
    return walls, flats


def make():
    rows = [(k, int(s), t) for k, s, *t in (line.split() for line in TABLE.splitlines() if line)]
    walls, flats = doom_names()
    names = sorted(set(walls + flats))
    exact = {t: (k, s) for k, s, ts in rows for t in ts}
    chosen = {}
    for n in names:
        sky = n in SKY or n == "F_SKY1"
        hit = ("segment2/11C58", 64) if sky else exact.get(n) or next(((k, s) for k, s, ts in rows if any(fnmatch.fnmatchcase(n, t) for t in ts)), None)
        assert hit, f"no tile for {n}"
        chosen[n] = hit
    unknown = [t for _, _, ts in rows for t in ts if not fnmatch.filter(names, t)]
    assert not unknown, unknown
    keys = [k for k in dict.fromkeys(k for k, _, _ in rows) if any(c[0] == k for c in chosen.values())]
    rom, where, blocks, tiles = ROM.read_bytes(), symbols(), {}, []
    for k in keys:
        b, f = source(k)
        if b not in blocks:
            blocks[b] = mio0(rom[slice(*where[b])])
        a = png.read(f)
        off = blocks[b].find(texels(a))
        assert off >= 0 and off % 8 == 0, k
        solid = a[a[..., 3] > 127][:, :3]
        tiles.append(dict(name=k, bin=b, offset=off, width=a.shape[1], height=a.shape[0], alpha=bool((a[..., 3] < 128).any()), color=[int(v) for v in solid.mean(0).round()]))
    out = {
        "tiles": tiles,
        "map": {n: [keys.index(k), s] for n, (k, s) in chosen.items()},
        "sky": {n: dict(name=s, rom_start=f"_{s}_skybox_mio0SegmentRomStart", rom_end=f"_{s}_skybox_mio0SegmentRomEnd", rom=list(where[s + "_skybox_mio0"])) for n, s in SKY.items()},
        "animated": {keys.index(k): v for k, v in FLOW.items() if k in keys},
        "doors": [n for n in names if any(fnmatch.fnmatchcase(n, t) for t in DOORS)],
        "bins": {b: dict(rom_start=f"_{b}SegmentRomStart", rom_end=f"_{b}SegmentRomEnd", rom=list(where[b]), size=len(u), need=max(t["offset"] + t["width"] * t["height"] * 2 for t in tiles if t["bin"] == b)) for b, u in blocks.items()},
    }
    parts = [f'"{k}": ' + ("[\n" + ",\n".join(map(json.dumps, v)) + "\n]" if isinstance(v, list) else "{\n" + ",\n".join(f"{json.dumps(str(n))}: {json.dumps(x)}" for n, x in v.items()) + "\n}") for k, v in out.items()]
    (HERE / "tiles.json").write_text("{\n" + ",\n".join(parts) + "\n}\n")
    print(len(tiles), "tiles,", sum(t["width"] * t["height"] * 2 for t in tiles), "bytes,", len(blocks), "bins,", len(names), "names")


def check():
    j, rom, where = load(), ROM.read_bytes(), symbols()
    blocks = {}
    for b, v in j["bins"].items():
        assert list(where[b]) == v["rom"], b
        blocks[b] = mio0(rom[slice(*v["rom"])])
        assert len(blocks[b]) == v["size"] >= v["need"] == max(t["offset"] + t["width"] * t["height"] * 2 for t in j["tiles"] if t["bin"] == b), b
    for t in j["tiles"]:
        b, f = source(t["name"])
        a = png.read(f)
        assert (b, a.shape[:2]) == (t["bin"], (t["height"], t["width"])) and a.size // 2 <= 4096, t
        assert {t["width"], t["height"]} <= {32, 64}, t
        assert blocks[b][t["offset"]:t["offset"] + a.size // 2] == texels(a), t
        assert t["alpha"] == bool((a[..., 3] < 128).any()), t
        named = re.search(r"\.([0-9A-F]{5})\.rgba16", f.name)
        assert b == "segment2_mio0" or not named or int(named[1], 16) == t["offset"], t  # the names of segment2 are not the US offsets
    walls, flats = doom_names()
    assert set(j["map"]) == set(walls) | set(flats)
    assert all(0 <= i < len(j["tiles"]) and s in (32, 64, 128) for i, s in j["map"].values())
    assert {i for i, _ in j["map"].values()} == set(range(len(j["tiles"])))
    assert all(0 <= int(i) < len(j["tiles"]) for i in j["animated"])
    assert set(j["doors"]) <= set(walls)
    for v in j["sky"].values():
        assert list(where[v["name"] + "_skybox_mio0"]) == v["rom"] and rom[v["rom"][0]:][:4] == b"MIO0"
    print(f"ok: {len(j['tiles'])} tiles in {len(blocks)} bins equal the cartridge, {len(walls)} wall textures and {len(flats)} flats mapped, names in both: {sorted(set(walls) & set(flats))}")


if __name__ == "__main__":
    {"make": make, "check": check}[sys.argv[1]]()
