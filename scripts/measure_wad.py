"""Measures how much memory and loading time every Doom level needs. Reads your WAD, writes only numbers.
    python scripts/measure_wad.py <DOOM.WAD> <linuxdoom-1.10 folder>
What a level needs follows from id's source: info.c (monsters -> frames, sounds, missiles), p_spec.c (animated pictures), p_switch.c (switches), sounds.c."""
import collections
import pathlib
import re
import struct
import sys
import zlib

SPEED = 1281840 / ((17403 - 7883) / 59.826)  # bytes per second, sm64-videocompiler/logs/noise_full_memory.txt
wad = pathlib.Path(sys.argv[1]).read_bytes()
src = pathlib.Path(sys.argv[2])
n, at = struct.unpack("<ii", wad[4:12])
lumps = []
for i in range(n):
    o, s, name = struct.unpack("<ii8s", wad[at + 16 * i:at + 16 * i + 16])
    lumps.append((name.split(b"\0")[0].decode("latin-1").upper(), wad[o:o + s]))
index = {name: i for i, (name, _) in enumerate(lumps)}
packed = [len(zlib.compress(d, 9)) if d else 0 for _, d in lumps]


def between(a, b):
    a = [i for i, (x, _) in enumerate(lumps) if x in a][0]
    b = [i for i, (x, _) in enumerate(lumps) if x in b][-1]
    return [i for i in range(a + 1, b) if lumps[i][1]]


FLATS, SPRITES = between(("F_START", "FF_START"), ("F_END", "FF_END")), between(("S_START", "SS_START"), ("S_END", "SS_END"))
flat = {lumps[i][0]: i for i in FLATS}
MAP = re.compile(r"^(E\dM\d|MAP\d\d)$")
levels = [i for i, (x, _) in enumerate(lumps) if MAP.match(x)]
PARTS = ("THINGS", "LINEDEFS", "SIDEDEFS", "VERTEXES", "SEGS", "SSECTORS", "NODES", "SECTORS", "REJECT", "BLOCKMAP")

# wall textures -> patches
names = lumps[index["PNAMES"]][1]
pnames = [names[4 + 8 * i:12 + 8 * i].split(b"\0")[0].decode("latin-1").upper() for i in range(struct.unpack("<i", names[:4])[0])]
textures, order = {}, []
for t in ("TEXTURE1", "TEXTURE2"):
    if t in index:
        d = lumps[index[t]][1]
        for o in struct.unpack(f"<{struct.unpack('<i', d[:4])[0]}i", d[4:4 + 4 * struct.unpack('<i', d[:4])[0]]):
            name = d[o:o + 8].split(b"\0")[0].decode("latin-1").upper()
            count = struct.unpack("<h", d[o + 20:o + 22])[0]
            textures[name] = {index[pnames[struct.unpack("<h", d[o + 22 + 10 * k + 4:o + 22 + 10 * k + 6])[0]]] for k in range(count) if pnames[struct.unpack("<h", d[o + 22 + 10 * k + 4:o + 22 + 10 * k + 6])[0]] in index}
            order.append(name)
flat_order = [lumps[i][0] for i in FLATS]

# rules of the source
text = (src / "info.c").read_text(encoding="latin-1")
header = (src / "info.h").read_text(encoding="latin-1")
state_names = re.findall(r"^\s*(S_\w+)", header[header.index("S_NULL"):header.index("NUMSTATES")], re.M)
states = re.findall(r"\{SPR_(\w+),(\d+),-?\d+,\{(\w+)\},(S_\w+)", text)
assert len(states) == len(state_names), (len(states), len(state_names))
state = {s: x for s, x in zip(state_names, states)}
blocks = re.findall(r"\{\s*//\s*(MT_\w+)(.*?)\n\s*\}", text[text.index("mobjinfo["):], re.S)
kind = {}
for name, body in blocks:
    v = dict((b, a.strip()) for a, b in re.findall(r"^\s*([^/\n]+?),?\s*//\s*(\w+)", body, re.M))
    kind[name] = v
by_number = {int(v["doomednum"]): k for k, v in kind.items() if v["doomednum"].lstrip("-").isdigit() and int(v["doomednum"]) > 0}
MISSILE = {"A_TroopAttack": "MT_TROOPSHOT", "A_HeadAttack": "MT_HEADSHOT", "A_BruisAttack": "MT_BRUISERSHOT", "A_CyberAttack": "MT_ROCKET", "A_SkullAttack": "MT_SKULL", "A_PainAttack": "MT_SKULL",
           "A_FatAttack1": "MT_FATSHOT", "A_SkelMissile": "MT_TRACER", "A_BspiAttack": "MT_ARACHPLAZ", "A_VileTarget": "MT_FIRE", "A_BrainSpit": "MT_SPAWNSHOT"}
DROP = {"MT_POSSESSED": "MT_CLIP", "MT_WOLFSS": "MT_CLIP", "MT_SHOTGUY": "MT_SHOTGUN", "MT_CHAINGUY": "MT_CHAINGUN"}


def chain(start):
    seen, todo = set(), [start]
    while todo:
        s = todo.pop()
        if s in seen or s in ("S_NULL", "0") or s not in state:
            continue
        seen.add(s)
        todo.append(state[s][3])
    return seen


def frames(s):
    return state[s][0], int(state[s][1]) & 0x7FFF


def closure(kinds):
    """everything these things can turn into: frames and sounds"""
    done, todo, pic, snd = set(), list(kinds), set(), set()
    while todo:
        k = todo.pop()
        if k in done or k not in kind:
            continue
        done.add(k)
        if k in DROP:
            todo.append(DROP[k])
        for f in ("spawnstate", "seestate", "painstate", "meleestate", "missilestate", "deathstate", "xdeathstate", "raisestate"):
            for s in chain(kind[k].get(f, "S_NULL")):
                pic.add(frames(s))
                if state[s][2] in MISSILE:
                    todo.append(MISSILE[state[s][2]])
        for f in ("seesound", "attacksound", "painsound", "deathsound", "activesound"):
            m = re.match(r"sfx_(\w+)", kind[k].get(f, ""))
            if m and m[1] != "None":
                snd |= {m[1]} | ({"posit2", "posit3"} if m[1] == "posit1" else {"podth2", "podth3"} if m[1] == "podth1" else {"bgsit2"} if m[1] == "bgsit1" else {"bgdth2"} if m[1] == "bgdth1" else set())
    return pic, snd


def sprite_lumps(pic):
    return {i for i in SPRITES for a, b in ((lumps[i][0][:4], lumps[i][0][4:6]), (lumps[i][0][:4], lumps[i][0][6:8])) if b and (a, ord(b[0]) - 65) in pic}


sound = {lumps[i][0][2:].lower(): i for i in range(n) if lumps[i][0].startswith("DS")}
doom2 = "MAP01" in index
weapons = set()
for s in state_names[1:state_names.index("S_BLOOD1")]:
    if doom2 or not state[s][0].startswith("SHT2"):
        weapons.add(frames(s))
player_pic, player_snd = closure(["MT_PLAYER", "MT_PUFF", "MT_BLOOD", "MT_TFOG", "MT_IFOG", "MT_ROCKET", "MT_PLASMA", "MT_BFG", "MT_EXTRABFG", "MT_CLIP", "MT_SHOTGUN"])
monster_snd = set()
for v in kind.values():
    for f in ("seesound", "attacksound", "painsound", "deathsound", "activesound"):
        m = re.match(r"sfx_(\w+)", v.get(f, ""))
        if m:
            monster_snd.add(m[1])
monster_snd |= {"posit2", "posit3", "podth2", "podth3", "bgsit2", "bgdth2"}
always_snd = {s for s in sound if s not in monster_snd} | player_snd
play = {index[x] for x in ("PLAYPAL", "COLORMAP") if x in index}
hud = {i for i in range(n) if re.match(r"^(ST(?!EP)|AMMNUM|M_|BRDR)", lumps[i][0]) and lumps[i][1] and i not in SPRITES and i not in FLATS}
common = play | hud | sprite_lumps(player_pic | weapons) | {sound[s] for s in always_snd if s in sound}

ANIM = re.findall(r"\{(true|false),\s*\"(\w+)\",\s*\"(\w+)\",\s*\d+\}", (src / "p_spec.c").read_text(encoding="latin-1"))
SWITCH = re.findall(r"\{\"(SW1\w+)\",\s*\"(SW2\w+)\",\s*\d\}", (src / "p_switch.c").read_text(encoding="latin-1"))


def raw(s):
    return sum(len(lumps[i][1]) for i in s)


def pack(s):
    return sum(packed[i] for i in s)


kb = lambda v: f"{v / 1024:8.0f}"
print(f"{pathlib.Path(sys.argv[1]).name}: {len(wad)} bytes, {len(levels)} levels, {sum(len(d) for _, d in lumps)} bytes in {n} entries")
kinds = collections.OrderedDict((k, set()) for k in ("levels", "wall patches", "floors", "monsters, things, weapons", "sounds", "PC speaker sounds", "music", "demos", "menus, fonts, screens, tables"))
patches = set().union(*textures.values())
inside = {j for i in levels for j in range(i + 1, i + 11)}
for i, (x, d) in enumerate(lumps):
    k = ("levels" if i in inside else "wall patches" if i in patches else "floors" if i in set(FLATS) else "monsters, things, weapons" if i in set(SPRITES) else "sounds" if x.startswith("DS") else
         "PC speaker sounds" if x.startswith("DP") else "music" if x.startswith("D_") else "demos" if x.startswith("DEMO") else "menus, fonts, screens, tables")
    kinds[k].add(i)
print("\nThe whole file, KB                raw  packed (zlib, every entry by itself)")
for k, s in kinds.items():
    print(f"  {k:30}{kb(raw(s))}{kb(pack(s))}")
left = set().union(*(s for k, s in kinds.items() if k not in ("PC speaker sounds", "demos")))
print(f"  {'all without PC sounds, demos':30}{kb(raw(left))}{kb(pack(left))}   loading packed {pack(left) / SPEED / 60:.1f} min")
print(f"\nNeeded in every level: {raw(common) / 1024:.0f} KB raw, {pack(common) / 1024:.0f} KB packed (weapons, player, shots, status bar, menu, common sounds)")
print("\nPer level, KB, on top of that. map = the level's own entries, live = what Doom's own structures for it take, estimated from the source")
print("level   things   map  walls floors monsters sounds music |   raw packed  load s |  live")
rows = []
for i in levels:
    p = {x: lumps[i + 1 + k][1] for k, x in enumerate(PARTS)}
    assert [lumps[i + 1 + k][0] for k in range(10)] == list(PARTS)
    side = p["SIDEDEFS"]
    tex = {side[o + a:o + a + 8].split(b"\0")[0].decode("latin-1").upper() for o in range(0, len(side), 30) for a in (4, 12, 20)} - {"-", ""}
    sec = p["SECTORS"]
    fl = {sec[o + a:o + a + 8].split(b"\0")[0].decode("latin-1").upper() for o in range(0, len(sec), 26) for a in (4, 12)}
    for is_tex, last, first in ANIM:
        seq, used = (order, tex) if is_tex == "true" else (flat_order, fl)
        if first in seq and last in seq:
            group = seq[seq.index(first):seq.index(last) + 1]
            if used & set(group):
                used |= set(group)
    for a, b in SWITCH:
        if a in tex or b in tex:
            tex |= {a, b}
    name = lumps[i][0]
    tex.add("SKY" + (name[1] if name[0] == "E" else "1" if int(name[3:]) < 12 else "2" if int(name[3:]) < 21 else "3"))
    th = [struct.unpack("<5h", p["THINGS"][o:o + 10]) for o in range(0, len(p["THINGS"]), 10)]
    things = [t for t in th if not t[4] & 16 and t[3] not in (1, 2, 3, 4, 11)]
    unknown = {t[3] for t in things} - set(by_number)
    assert not unknown, (name, unknown)
    pic, snd = closure({by_number[t[3]] for t in things})
    groups = dict(map=set(range(i + 1, i + 11)), walls=set().union(*(textures.get(t, set()) for t in tex)), floors={flat[f] for f in fl if f in flat}, monsters=sprite_lumps(pic) - common,
                  sounds={sound[s] for s in snd if s in sound} - common, music={index["D_" + name]} if "D_" + name in index else set())
    if not groups["music"]:  # Doom II names its songs, Ultimate Doom's episode 4 borrows songs
        songs = [j for j in range(n) if lumps[j][0].startswith("D_")]
        groups["music"] = {max(songs, key=lambda j: len(lumps[j][1]))}
    every = set().union(*groups.values())
    # sizes of vertex, seg, subsector, side, line, sector, node and mobj in 32-bit code, with 24 bytes of zone header for a thing
    live = len(p["VERTEXES"]) // 4 * 8 + len(p["SEGS"]) // 12 * 32 + len(p["SSECTORS"]) // 4 * 8 + len(side) // 30 * 20 + len(p["LINEDEFS"]) // 14 * 68 + len(sec) // 26 * 96 + len(p["NODES"]) // 28 * 52 + len(p["REJECT"]) + len(p["BLOCKMAP"]) + len(things) * 176
    rows.append((name, raw(every), pack(every), live, every, raw(groups["map"])))
    print(f"{name:6}{len(things):7}" + "".join(f"{raw(groups[g]) / 1024:{w}.0f}" for g, w in (("map", 7), ("walls", 7), ("floors", 7), ("monsters", 9), ("sounds", 7), ("music", 6))) +
          f" |{raw(every) / 1024:6.0f}{pack(every) / 1024:7.0f}{pack(every) / SPEED:8.0f} |{live / 1024:6.0f}")
big = max(rows, key=lambda r: r[1] - r[5] + r[3])
work = big[1] - big[5] + big[3] + raw(common)
print(f"\nMost demanding level: {big[0]}. All its pictures and sounds unpacked, Doom's structures and the common part: {work / 1024:.0f} KB")
print(f"Average loading time of a level, packed: {sum(r[2] for r in rows) / len(rows) / SPEED:.0f} s, longest {max(r[2] for r in rows) / SPEED:.0f} s, the common part once {pack(common) / SPEED:.0f} s")
print(f"Whole game packed in memory + most demanding level unpacked: {(pack(left) + work) / 1024:.0f} KB")
FREE = {4: 2614 - 63, 8: 6710 - 63}  # KB for data and heap, see FEASIBILITY.md, minus one 320x200 screen for Doom's renderer
if not doom2:
    print("\nOne episode in memory: everything it needs unpacked, only the maps stay packed until their level starts. KB")
    print(f"episode  packed  loads min | pictures, sounds, music  packed maps  largest live |  sum, of {FREE[8]} with 8 MB")
    for e in "1234":
        own = [r for r in rows if r[0][1] == e]
        s = set().union(*(r[4] for r in own)) | common
        maps = s & inside
        total = raw(s - maps) + pack(maps) + max(r[3] for r in own)
        print(f"{e:7}{pack(s) / 1024:8.0f}{pack(s) / SPEED / 60:11.1f} |{raw(s - maps) / 1024:24.0f}{pack(maps) / 1024:13.0f}{max(r[3] for r in own) / 1024:14.0f} |{total / 1024:6.0f}  {'fits' if total / 1024 < FREE[8] else 'TOO MUCH'}, {FREE[8] - total / 1024:.0f} left")
    small = [r[0] for r in rows if (r[1] - r[5] + r[3] + raw(common)) / 1024 < FREE[4]]
    print(f"\nOne level at a time, unpacked, in {FREE[4]} KB (4 MB console): {len(small)} of {len(rows)} levels fit: {' '.join(small)}")
