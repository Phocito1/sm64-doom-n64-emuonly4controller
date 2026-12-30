"""Compiles everything that is the same for all players into build/program: the game, both loaders, the start program of the emulator. Needs the decompilation and a MIPS gcc (config.json).
Nothing of a WAD is in there. After it: tools/build.py.

    python tools/compile.py
"""
import hashlib
import json
import pathlib
import re
import subprocess

import cast_c
import config
import start

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
OUT = BUILD / "program"
SM64, BIN = config.get("decomp"), config.get("mips")
BASE = 0x80400000
WAIT = 228281  # start/boot.S: 107 ms
SMALL = ["-mabi=32", "-march=vr4300", "-mfix4300", "-mno-abicalls", "-fno-pic", "-G0", "-msoft-float", "-Os", "-ffreestanding", "-fno-builtin", "-ffunction-sections", "-Wall", "-Wextra"]
FLAGS = ["-mabi=32", "-march=vr4300", "-mfix4300", "-mno-abicalls", "-mno-shared", "-fno-pic", "-G0", "-mhard-float", "-mno-check-zero-division", "-O2", "-ffreestanding", "-fno-builtin", "-fno-strict-aliasing",
         "-fwrapv", "-fsigned-char", "-fno-common", "-ffast-math", "-ftrapping-math", "-fno-associative-math", "-fno-tree-loop-distribute-patterns", "-ffunction-sections", "-fdata-sections", "-g", "-std=gnu11", "-Wall", "-Wextra", "-Wno-unused-parameter", "-Wno-missing-field-initializers",
         "-nostdinc", "-DTARGET_N64", "-D_LANGUAGE_C", "-DVERSION_US=1", "-DF3D_OLD=1", "-D_FINALROM=1", "-DAVOID_UB=1", "-DNON_MATCHING=1",
         *(f"-I{SM64 / d}" for d in ("include", "build/us", "build/us/include", "src", ".", "include/libc")), f"-I{BUILD}"]


def tool(name, *args):
    r = subprocess.run([str(BIN / f"mips64-elf-{name}"), *map(str, args)], capture_output=True, text=True)
    if r.stderr.strip():
        print(r.stderr.strip()[:6000])
    if r.returncode:
        raise SystemExit(f"{name} failed")
    return r.stdout


def symbols(elf):
    return {m[2]: int(m[1], 16) & 0xFFFFFFFF for line in tool("nm", elf).splitlines() for m in [re.match(r"([0-9a-f]+) \w (\w+)$", line)] if m}


def small(source, address, name, entry, names="", flags=()):
    """-> a small program linked at an address"""
    o, script = BUILD / "obj" / f"{name}.o", BUILD / "obj" / f"{name}.ld"
    script.write_text(f"SECTIONS {{ . = {address:#x}; .text : {{ *(.text.start) *(.text*) *(.rodata*) }} .bss : {{ *(.data*) *(.bss*) *(COMMON) }} ASSERT(SIZEOF(.bss) == 0, \"no variables here\") "
                      f"/DISCARD/ : {{ *(.reginfo) *(.MIPS.abiflags) *(.pdr) *(.comment) *(.gnu.attributes) }} }}\n{names}")
    tool("gcc", *SMALL, *flags, "-c", source, "-o", o)
    tool("ld", "--no-warn-mismatch", "-e", entry, "-T", script, o, "-o", o.with_suffix(".elf"))
    tool("objcopy", "-O", "binary", "-j", ".text", o.with_suffix(".elf"), o.with_suffix(".bin"))
    assert symbols(o.with_suffix(".elf"))[entry] == address
    return o.with_suffix(".bin").read_bytes()


def loaders(game):
    names = "".join(f"PROVIDE({n} = {x:#x});\n" for n, x in game.items() if n not in ("start", "stage1", "load"))
    out = [small(ROOT / "start/loader.c", start.LOADER, f"loader_{name}", "start", names, flags) for name, flags in (("device", ["-DDEVICE"]), ("pads", []))]
    assert max(map(len, out)) <= start.LOADER_SIZE, [len(x) for x in out]
    return out


def check_stage1():
    """the recorded start must hold the stage 1 that stands in start/stage1.S"""
    s = small(ROOT / "start/stage1.S", start.STAGE1, "stage1", "stage1")
    while s[-8:] == bytes(8):
        s = s[:-4]
    P, run = start.fixed()
    reads = list(zip(*P))[run:]
    want = start.stage1_words(s, config.get("rom").read_bytes())
    at = 0
    for x in want:
        at = reads.index(x, at) + 1
    assert sum(x[1] == 0x8798 for x in reads) == len(want), "stage 1 in start_us.json is another one"


def game_code():
    """-> the program as bytes from BASE on, its symbols and their sizes"""
    o = BUILD / "obj"
    objects = []
    cast_c.make()
    for f in sorted((ROOT / "src").glob("*.[cS]")):
        obj = o / (f.stem + ".o")
        newest = max(x.stat().st_mtime for x in [f, *(ROOT / "src").glob("*.h"), ROOT / "start/transfer.h", pathlib.Path(__file__), *([BUILD / "cast_table.h"] if f.stem == "cast" else [])])
        if not obj.exists() or obj.stat().st_mtime < newest:
            tool("gcc", *(FLAGS if f.suffix == ".c" else FLAGS[:9]), "-c", f, "-o", obj)
        objects.append(obj)
    tool("ld", "--no-warn-mismatch", "--gc-sections", "-T", ROOT / "src/game.ld", "-R", SM64 / "build/us/sm64.us.elf", *objects, "-o", o / "game.elf", "-Map", o / "game.map")
    tool("objcopy", "-O", "binary", "-j", ".text", "-j", ".data", o / "game.elf", o / "game.bin")
    S = symbols(o / "game.elf")
    sizes = {m[2]: int(m[1], 16) for line in tool("nm", "-S", o / "game.elf").splitlines() for m in [re.match(r"[0-9a-f]+ ([0-9a-f]+) \w (\w+)$", line)] if m}
    program = (o / "game.bin").read_bytes().ljust(S["packed"] - BASE, b"\0")
    return start.MAGIC + program[4:], S, sizes


def main():
    (BUILD / "obj").mkdir(parents=True, exist_ok=True), OUT.mkdir(exist_ok=True)
    check_stage1()
    program, S, sizes = game_code()
    device, pads = loaders(symbols(SM64 / "build/us/sm64.us.elf"))
    boot = small(ROOT / "start/boot.S", 0xBFC00000, "boot_chip", "start", flags=[f"-DWAIT={WAIT}"])
    assert len(boot) <= 1984
    for name, data in (("game.bin", program), ("loader_device.bin", device), ("loader_pads.bin", pads), ("boot.bin", boot.ljust(1984, b"\0"))):
        (OUT / name).write_bytes(data)
    (OUT / "program.json").write_text(json.dumps({"base": BASE, "packed": S["packed"], "entry": S["entry"], "mailbox": S["mailbox"], "state": [v for name in ("player", "game", "mobs", "mobsUsed") for v in (S[name], sizes[name])]}))
    (BUILD / "symbols.json").write_text(json.dumps(S))
    print(f"game {len(program)} bytes, up to {S['packed']:#x}, loaders {len(device)} and {len(pads)} of {start.LOADER_SIZE} bytes, boot program {len(boot)}, SHA-1 of the game {hashlib.sha1(program).hexdigest()}")


if __name__ == "__main__":
    main()
