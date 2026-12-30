"""Makes build/cast_table.h from tools/cast.json (who plays what) and the numbers of the game below. compile.py calls it."""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent

# foe: health, speed (units a frame), attack, damage of touch or shot, range, radius at most
FOES = {
    "TROOPER": (20, 7, "ATT_SHOT", 7, 4200, 60), "GUNNER": (35, 8, "ATT_SHOT", 13, 4200, 60), "IMP": (60, 10, "ATT_SHOT", 12, 4500, 60), "CHARGER": (140, 18, "ATT_TOUCH", 14, 0, 80), "GHOST": (120, 16, "ATT_TOUCH", 14, 0, 75),
    "SOUL": (60, 12, "ATT_RUSH", 12, 2600, 50), "EYE": (300, 9, "ATT_SHOT", 20, 4500, 90), "BRUTE": (650, 11, "ATT_SHOT", 30, 5000, 80), "BOSS_KING": (2400, 15, "ATT_THREE", 45, 7000, 160), "BOSS_BOWSER": (2600, 12, "ATT_FAN", 16, 7000, 210),
}
FLIES = {"SOUL", "EYE", "GHOST_boo", "GUNNER_snufit", "GUNNER_enemy_lakitu"}
# our shot: name in cast.json, radius, speed
SHOTS = {
    "SHOT_COIN": ("coin", 12, 150), "SHOT_BOMB": ("bobomb", 20, 75), "SHOT_FLAME": ("player_fire", 26, 95), "SHOT_STAR": ("star", 60, 80), "SHOT_SHELL": ("red_shell", 40, 70),
    "FOE_COIN": ("enemy_shot", 10, 80), "FOE_FIRE": ("fire", 18, 40), "FOE_BLUE": ("blue_fire", 26, 48), "FOE_MARBLE": ("marble", 24, 40), "FOE_SHELL": ("shell", 22, 52), "FOE_SPINY": ("spiny_ball", 24, 48),
    "FOE_PELLET": ("ball_small", 12, 75), "FOE_BALL": ("ball", 34, 50), "FOE_BOMB": ("bomb", 30, 62), "FOE_FLAMES": ("bowser_fire", 40, 46),
}
SOLID = {"BARREL": 40, "LAMP": 40, "CANDLES": 40, "PILLAR": 44, "PILLAR_A": 44, "PILLAR_B": 44, "BOX_A": 40, "BOX_B": 40, "TREE": 40, "TREE_BIG": 60, "STUMP": 30, "LIT_STONE": 40, "TORCH_BLUE": 40, "TORCH_GREEN": 40, "TORCH_RED": 40,
         "FIRE_BLUE": 36, "FIRE_GREEN": 36, "FIRE_RED": 36, "SIGN": 30}
OTHER_LOOK = {17: ("blue_coin", 1.6, 10), 2010: ("red_coin", 1.1, 10), 2047: ("blue_coin", 1.2, 10), 2046: ("red_coin", 1.4, 10)}
KEYS = {"KEY_BLUE": "bowser_key_blue", "KEY_RED": "bowser_key_red"}
CYCLES = {"green_flame", "yellow_coin", "yellow_coin_no_shadow", "blue_coin", "red_coin", "red_flame", "blue_flame", "explosion", "sparkles"}
SPINS = {"red_shell", "gloves", "bowser_key_blue", "bowser_key_red", "star", "koopa_shell", "heart", "bowser_key", "marios_cap", "wing_cap", "metal_cap", "winged_metal_cap", "exclamation_box", "cartoon_star"}


def things():
    text = (ROOT / "src/things.h").read_text()
    return [(n, [int(v) for v in d.split()]) for n, d in re.findall(r"^\s*THING\((\w+),([^,)]*)\)", text, re.M)]


def make():
    J = json.loads((ROOT / "tools/cast.json").read_text())
    A, geos = J["actors"], []
    for new, old, layout in (("red_shell", "koopa_shell", "SEG0(redShellGeo)"), ("gloves", "koopa_shell", "SEG0(glovesGeo)"), ("bowser_key_blue", "bowser_key", "SEG0(blueKeyGeo)"), ("bowser_key_red", "bowser_key", "SEG0(redKeyGeo)"), ("green_flame", "blue_flame", "SEG0(greenFlameGeo)")):  # made in src/cast.c
        A[new] = {**A[old], "geo": layout}

    def geo(actor):
        if actor is None:
            return 0
        if actor not in geos:
            geos.append(actor)
        return geos.index(actor) + 1

    def look(actor, *more, spin=True):
        out = list(more)
        if A[actor]["billboard"]:
            out.append("LOOK_BILLBOARD")
        if actor in CYCLES:
            out.append("LOOK_CYCLE")
        if actor in SPINS and spin:
            out.append("LOOK_SPIN")
        return " | ".join(out) or "0"

    def anims(actor):
        a = A[actor]["animations"]
        return f"(void *) {a['list']}" if a else "NULL"

    def row(**k): return "{ " + ", ".join(f".{a} = {b}" for a, b in k.items()) + " }"

    def scales(s):
        s = s if isinstance(s, list) else [s, s, s]
        return dict(scale=f"{float(s[0])}f", tall=f"{s[1] / s[0]:.4f}f")

    out = ["/* made by tools/cast_c.py */"]
    base = {}
    for name, numbers in things()[2:]:
        d = str(numbers[0])
        if name in FOES:
            continue
        if int(d) in OTHER_LOOK:
            actor, s, y = OTHER_LOOK[int(d)]
            p = dict(actor=actor, scale=s, y_offset=y)
        else:
            p = J["pickups"].get(d) or J["decorations"].get(d)
        if name == "BARREL":
            b = next(iter(J["cast"].values()))["2035"]
            p = dict(actor=b["actor"], scale=b["scale"], y_offset=b["y_offset"])
        actor = p.get("actor") or p["model"]
        actor = KEYS.get(name, actor)
        item = d in J["pickups"]
        gun = name.startswith("W_") and name not in ("W_SHELL", "W_RED", "W_GRAB")
        more = (["LOOK_SOLID"] if name in SOLID else []) + (["LOOK_HOVER"] if item and (gun or actor in SPINS) else []) + (["LOOK_SPIN"] if gun else []) + (["LOOK_HOVER", "LOOK_SPIN"] if name == "P_MAP" else [])  # the map looks like the signs that only stand around
        k = dict(geo=geo(actor), look=look(actor, *more), lift=p["y_offset"], radius=SOLID.get(name, 30), height=110 if name == "BARREL" else 160 if name in SOLID else 60, health=20, **scales(p["scale"]), state=p.get("oAnimState", 0), opacity=p.get("oOpacity", 255))
        top = p.get("icon") or p.get("top")
        if p.get("colour") == "green":
            top = "green_flame"
        if top:
            s = p.get("icon_scale") or p.get("top_scale")
            k |= dict(topGeo=geo(top), topScale=f"{float(s)}f", topLift=p.get("top_y_offset") or round(78 - A[top]["bottom"] * s), topLook=look(top))
        if actor == "bobomb_buddy" or name == "BARREL":
            k["anims"] = anims(actor)
        base["T_" + name] = row(**k)
    for name, (shot, radius, speed) in SHOTS.items():
        p = J["shots"][shot]
        a = A[p["actor"]]
        s = p["scale"]
        base["T_" + name] = row(geo=geo(p["actor"]), look=look(p["actor"]), lift=round(-(a["bottom"] + a["top"]) / 2 * s), radius=radius, height=0, speed=f"{speed}.0f", **scales(s), opacity=255, state=0)
    base["T_FX_MIST"] = row(geo=geo("mist"), look="LOOK_BILLBOARD", scale="1.2f", tall="1.0f", opacity=255)
    base["T_FX_BOOM"] = row(geo=geo("explosion"), look="LOOK_BILLBOARD", scale="2.2f", tall="1.0f", opacity=255)
    base["T_FX_SPARK"] = row(geo=geo("sparkles"), look="LOOK_BILLBOARD", scale="0.7f", tall="1.0f", opacity=255)

    sets = []
    for pair, cast in J["cast"].items():
        rows = []
        for r in cast.values():
            n = r["kind"]
            if n not in FOES:
                continue
            health, speed, attack, damage, reach, most = FOES[n]
            an, so, actor = r["animations"], r["sounds"], r["actor"]
            fly = n in FLIES or f"{n}_{actor}" in FLIES
            more = ["LOOK_SOLID"] + (["LOOK_FLY"] if fly else []) + (["LOOK_HIDE"] if n == "GHOST" else []) + (["LOOK_SNUFIT"] if actor == "snufit" else []) + (["LOOK_IRIS"] if actor == "mr_i" else [])
            shot = next((k for k, v in SHOTS.items() if v[0] == r["shot"] and not k.startswith("SHOT")), None)
            stand = an.get("stand", 0)
            k = dict(geo=geo(actor), look=look(actor, *more, spin=False), lift=r["y_offset"], radius=min(r["radius"], most), height=r["height"], health=health, **scales(r["scale"]), state=0, opacity=255, anims=anims(actor),
                     stand=stand, walk=an.get("walk", 0), shoot=an.get("attack", 0), hurt=an.get("hurt_anim", stand), die=an.get("die_anim", an.get("hurt_anim", stand)), windup=max(8, an.get("attack_at", 10)), speed=f"{speed}.0f", attack=attack,
                     shot=f"T_{shot}" if shot else 0, damage=damage, range=reach, wake=so["see"], fire=so["shoot"], pain=so["hurt"], death=so["die"])
            if n == "BRUTE" and actor == "whomp":
                k["windup"] = 14
            if actor == "koopa":
                k["weight"] = 2  # 3.1 ms of the graphics chip, the others 0.9 to 1.5
            if actor == "mr_i":
                k |= dict(topGeo=geo("mr_i_iris"), topScale=f"{float(r['scale'])}f", topLift=round(100 * r["scale"] + r["y_offset"]), topLook=0)
            rows.append((n, row(**k)))
        order = [n for n, _ in things() if n in FOES]
        rows.sort(key=lambda x: order.index(x[0]))
        sets.append((pair, rows))

    out.append("static const struct Kinds base[T_COUNT] = {")
    out += [f"    [{n}] = {r}," for n, r in base.items()] + ["};"]
    out.append(f"static const struct Kinds foes[{len(sets)}][{len(FOES)}] = {{")
    for pair, rows in sets:
        out += [f"    {{ /* groups {pair} */"] + [f"        {r}, /* {n} */" for n, r in rows] + ["    },"]
    out.append("};")
    groups = sorted({A[g]["group"] for g in geos})
    out.append("static const struct { const void *geo; u8 group; } geos[] = {\n    { NULL, 0 },")
    out += [f"    {{ {A[g]['geo']}, {A[g]['group'][5:] if A[g]['group'].startswith('group') else 0} }}," for g in geos] + ["};"]
    used = sorted({int(x) for p, _ in sets for x in p.split("+")})
    names = [f"_group{g}_{part}SegmentRom{end}" for g in used for part in ("mio0", "geo") for end in ("Start", "End")]
    out.append("static const struct { u8 number; u8 *model, *modelEnd, *geo, *geoEnd; } groups[] = {")
    out += [f"    {{ {g}, _group{g}_mio0SegmentRomStart, _group{g}_mio0SegmentRomEnd, _group{g}_geoSegmentRomStart, _group{g}_geoSegmentRomEnd }}," for g in used] + ["};"]
    out.append("static const u8 setGroups[][2] = { " + ", ".join("{ " + p.replace("+", ", ") + " }" for p, _ in sets) + " };")

    names = ["fist", "coin_pistol", "triple_coin_shot", "fast_coin_gun", "bobomb_launcher", "fire_gun", "star_cannon", "spinning_shell", "red_shell", "gloves"]
    parts, first = [], [0]
    for w in names:
        for p in J["weapons"][w]["parts"]:
            x, y, z = p["position"]
            parts.append(f"    {{ (Gfx *) {p['address']}, {float(p['scale'])}f, {{ {float(x)}f, {float(y)}f, {float(z)}f }}, {{ {', '.join(str(round(v)) for v in p['rotation'])} }}, {p['layer']} }}, /* {w}: {p['list']} */")
        first.append(len(parts))
    out.append("const struct Part weaponParts[] = {")
    out += parts + ["};", f"const u8 weaponFirst[] = {{ {', '.join(map(str, first))} }};"]
    (ROOT / "build/cast_table.h").write_text("\n".join(out) + "\n")
    return [p for p, _ in sets]


def level_sets():
    """level name -> number of its cast"""
    J = json.loads((ROOT / "tools/cast.json").read_text())
    pairs = list(J["cast"])
    return {k: pairs.index(f"{a}+{b}") for k, (a, b) in J["levels"].items()}


if __name__ == "__main__":
    print(make(), level_sets())
