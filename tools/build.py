"""Makes the finished input files from build/program (tools/compile.py), the player's own cartridge and the player's own DOOM.WAD. Pure Python, no compiler, no other packages.

    python tools/build.py [--rom SM64.z64] [--wad DOOM.WAD] [--program build/program] [--out build] [--levels all | E1M1,E1M2] [--episode N] [--pads]

coin-operated.n64replay  the whole input: four controllers up to our loader, then the data device in port 2 (docs/DEVICE.md)
coin-operated.m64        with --pads: the same game with four ordinary controllers and no device, as a Mupen64 movie. It loads for longer
Both have the levels and songs of the WAD inside: never pass them on, unless the licence of the WAD allows it, as Freedoom's does.
--episode is for WADs whose levels are too large to be in memory all at once, like freedoom1.wad: one input for each episode.
"""
import argparse
import hashlib
import json
import os
import pathlib
import time

import pack
import start

ROOT = pathlib.Path(__file__).resolve().parent.parent
TO = 0x80600000  # the first part arrives here and is unpacked to where it runs
MOST = 1500000  # bytes of all packed levels together: with so many, the largest level that was tested still has room when it runs


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--rom"), a.add_argument("--wad"), a.add_argument("--program", default=str(ROOT / "build/program")), a.add_argument("--out", default=str(ROOT / "build")), a.add_argument("--levels", default="all"), a.add_argument("--episode", help="only this one, for WADs that are too large in one piece"), a.add_argument("--pads", action="store_true"), a.add_argument("--own-song", action="store_true", help="our own song in every world, for films")
    a = a.parse_args()
    if a.episode:
        os.environ["COIN_EPISODE"] = a.episode
    if not a.rom or not a.wad:
        import config
        a.rom, a.wad = a.rom or config.get("rom"), a.wad or config.get("wad")
    t, out, program = time.time(), pathlib.Path(a.out), pathlib.Path(a.program)
    rom, F = pathlib.Path(a.rom).read_bytes(), json.loads((program / "program.json").read_text())
    if hashlib.sha1(rom).hexdigest() != start.ROM_SHA1:
        raise SystemExit("This is not the unmodified US version of Super Mario 64 as a .z64 file.")
    data, first, names = pack.build(a.levels, a.wad, a.rom, say=lambda x: print(x, flush=True), own_song=a.own_song)
    if len(data) > MOST:
        raise SystemExit(f"All levels of this WAD together are too large for the memory: {len(data)} bytes, {MOST} is the most. Use --episode 1, 2, 3 or 4 and make one input for each.")
    code = (program / "game.bin").read_bytes()
    assert F["base"] + len(code) == F["packed"]
    print("packing the program", flush=True)
    now, later = start.mio0(code + data[:first]), data[first:]
    sha = hashlib.sha1(code + data).hexdigest()
    facts = {"title": "Coin Operated", "expansion": 1, "game": sha[:12], "state": F["state"], "runs": F["mailbox"]}
    out.mkdir(parents=True, exist_ok=True)
    for mode, name in ((0, "device"), (1, "pads"))[:1 + a.pads]:
        P, run = start.fixed()
        for w in start.loader_words((program / f"loader_{name}.bin").read_bytes()):
            for k in range(4):
                P[k].append(w[k])
        code_starts, head = len(P[0]), start.header(now, TO, F["base"], F["entry"], mode, F["packed"] + first, later)
        if mode == 0:
            sent = start.blocks(head, now, later)
            file, d = out / "coin-operated.n64replay", start.n64replay(P, sent, {**facts, "pads_run": run, "loader": code_starts, "take": code_starts})
            print(f"{len(sent) // start.SENT} blocks, {1 + -(-len(now) // start.BLOCK)} of them before the title")
        else:
            more, count = start.pad_words(head, now, later)
            for k in range(4):
                P[k] += more[k]
            file, d = out / "coin-operated.m64", start.m64(P, {"title": "Coin Operated", "expansion": 1, "pads_run": run, "loader": code_starts, "take": code_starts + count, "state": F["state"][2:4], "runs": F["mailbox"]}, rom)
            print(f"{len(P[0])} reads of four controllers, {code_starts + count} of them before the title")
        temporary = file.with_suffix(".part")
        temporary.write_bytes(d), temporary.replace(file)
        print(f"{file}: {len(d)} bytes, SHA-1 {hashlib.sha1(d).hexdigest()}", flush=True)
    (out / "info.json").write_text(json.dumps({"game": sha, "levels": names, "program": len(code), "first": len(now), "later": len(later)}))
    print(f"program {len(code)} bytes, first part {len(now)}, during the game {len(later)}, {time.time() - t:.0f} s of work")


if __name__ == "__main__":
    main()
