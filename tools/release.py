"""Puts the download together in build/release: a folder and a zip with the input files of Freedoom's episodes, the emulator for the command line and the maker for other WADs. Also checksums and a virus scan with Windows Defender.
Run compile.py and for each episode of Freedoom build.py (--out build/freedoom/epN) before, and build sm64-doom-win: n64.dll, play.exe and their licences come from there.
Freedoom's licence and credits go along. Nothing of Mario 64 or of DOOM may get in: check() looks for that, and look_into() unpacks the input files.

    python tools/release.py [--version 1.1] [--no-scan]
"""
import argparse
import hashlib
import json
import lzma
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import zipfile

import config
import start

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
OUT = BUILD / "release"
WIN = config.get("win")
PYTHON = pathlib.Path(sys.base_prefix)
# what tools/build.py needs of the standard library. The rest stays out: smaller, and nothing that can go online
MODULES = """argparse ast bisect collections contextlib copy copyreg dataclasses dis enum fnmatch functools gettext glob hashlib importlib inspect io json keyword linecache locale lzma ntpath nturl2path opcode operator os pathlib posixpath re
reprlib shutil signal stat struct subprocess textwrap threading token tokenize traceback types typing urllib/__init__ urllib/parse ipaddress warnings weakref _weakrefset _collections_abc _compression _sitebuiltins abc codecs genericpath site sre_compile
encodings random math heapq tempfile selectors ctypes/__init__ string calendar datetime""".split()
BUILDER = ["tools/build.py", "tools/pack.py", "tools/guess.py", "tools/start.py", "tools/levels.py", "tools/cast_c.py", "tools/cast.json", "tools/tiles.json", "tools/music.py", "tools/midi.py", "tools/music_player.py", "tools/midi2seq.py", "tools/ourtune.py", "start/start_us.json", "src/things.h", "src/world.c"]
EPISODES = BUILD / "freedoom"  # ep1 to ep4, from tools/build.py --episode N --pads
PROGRAM = ["boot.bin", "game.bin", "loader_device.bin", "loader_pads.bin", "program.json"]


def put(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def python(folder):
    """a small Python from the one on this PC"""
    folder.mkdir()
    for n in ("python.exe", "python312.dll", "vcruntime140.dll"):
        put(PYTHON / n, folder / n)
    put(PYTHON / "DLLs/_lzma.pyd", folder / "_lzma.pyd")
    with zipfile.ZipFile(folder / "python312.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for m in MODULES:
            p = PYTHON / "Lib" / m
            for f in sorted(p.rglob("*.py")) if p.is_dir() else [p.with_suffix(".py")]:
                if f.exists() and "__pycache__" not in f.parts and "test" not in f.parts:
                    z.write(f, f.relative_to(PYTHON / "Lib").as_posix())
    (folder / "python312._pth").write_text("python312.zip\n.\n..\\builder\\tools\n")
    put(PYTHON / "LICENSE.txt", folder / "LICENSE.txt")


def fill(folder):
    for e in "1234":
        for kind in ("n64replay", "m64"):
            put(EPISODES / f"ep{e}/coin-operated.{kind}", folder / f"episodes/episode-{e}.{kind}")
    free = config.get("freedoom").parent  # its licence wants these to go along
    for n in ("COPYING.txt", "CREDITS.txt", "CREDITS-MUSIC.txt"):
        put(free / n, folder / "licenses/Freedoom" / n)
    for n in ("n64.dll", "play.exe"):
        put(WIN / "build" / n, folder / n)
    for f in (WIN / "build/licenses").glob("*.txt"):
        put(f, folder / "licenses" / f.name)
    # what makes input files from another WAD
    for n in PROGRAM:
        put(BUILD / "program" / n, folder / "program" / n)
    for n in BUILDER:
        put(ROOT / n, folder / "builder" / n)
    python(folder / "python")
    put(PYTHON / "LICENSE.txt", folder / "licenses/Python.txt")
    put(ROOT / "LICENSE", folder / "LICENSE.txt"), put(ROOT / "CREDITS.md", folder / "licenses/CREDITS.md"), put(ROOT / "docs/DEVICE.md", folder / "DEVICE.md")
    put(ROOT / "docs/release/README.txt", folder / "README.txt"), put(ROOT / "docs/release/make-input.bat", folder / "make-input.bat")


def unmio0(d, o=0):
    size, c, r = struct.unpack(">3I", d[o + 4:o + 16])
    out, c, r, n = bytearray(), c + o, r + o, 0
    while len(out) < size:
        if d[o + 16 + n // 8] >> 7 - n % 8 & 1:
            out.append(d[r])
            r += 1
        else:
            v = d[c] << 8 | d[c + 1]
            c += 2
            for _ in range((v >> 12) + 3):
                out.append(out[-(v & 0xFFF) - 1])
        n += 1
    return bytes(out[:size])


def look_into(folder):
    """Unpacks the finished input files. The program has to be the one of today, the .m64 the same game, and no 24 bytes of a level, a song or a table may also stand in the cartridge (packed or not) or in DOOM.WAD"""
    rom, bad, size = config.get("rom").read_bytes(), [], 24
    parts, at = [rom], rom.find(b"MIO0")
    while at >= 0:
        try:
            parts.append(unmio0(rom, at))
        except (IndexError, struct.error):
            pass  # only looked like the beginning of a packed block
        at = rom.find(b"MIO0", at + 4)
    tell = lambda x: len(set(x)) > size // 3 and len({b - a & 255 for a, b in zip(x, x[1:])}) > 4
    known = {d[i:i + size] for d in (*parts, config.get("wad").read_bytes()) for i in range(0, len(d) - size, 4) if tell(d[i:i + size])}
    code, F = (BUILD / "program/game.bin").read_bytes(), json.loads((BUILD / "program/program.json").read_text())
    for f in sorted(folder.glob("episodes/*.n64replay")):
        _, sent, info = start.read(f)
        raw = b"".join(sent[i:i + 48] for i in range(0, len(sent), 51))
        head = struct.unpack(">4s11I", raw[:48])
        first, more = head[1], head[8]
        place = 48 + first + -first % 48
        now, later = raw[48:48 + first], raw[place:place + more]
        whole = unmio0(now) + later
        if not whole.startswith(code) or hashlib.sha1(whole).hexdigest()[:12] != info["game"]:
            bad.append(f"{f.name}: not made with the program of today")
            continue
        data = whole[len(code):]
        tiles, levels, songs, count = struct.unpack(">4I", data[:16])
        rows = [struct.unpack(">8s2I4BI", data[i:i + 24]) for i in range(songs - 24 * levels, songs, 24)]
        places = [(r[1], r[2]) for r in rows] + [struct.unpack(">2I", data[songs + 8 * i:songs + 8 * i + 8]) for i in range(count)]
        pieces = [data[:songs + 8 * count]]
        for at, n in places:
            p = data[at]
            pieces.append(lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[{"id": lzma.FILTER_LZMA1, "dict_size": 1 << 20, "lc": p % 9, "lp": p // 9 % 5, "pb": p // 45}]).decompress(data[at + 1:], n))
            assert len(pieces[-1]) == n
        hits = sum(d[i:i + size] in known for d in pieces for i in range(len(d) - size))
        print(f"{f.name}: {levels} levels {rows[0][0][:4].decode()} to {rows[-1][0][:4].decode()}, {count} songs, {sum(map(len, pieces))} bytes unpacked, {hits} places like in the cartridge or DOOM.WAD", flush=True)
        if hits:
            bad.append(f"{f.name}: {hits} places like in the cartridge or DOOM.WAD")
        movie = f.with_suffix(".m64")
        if movie.exists():
            P, _ = start.fixed()
            for w in start.loader_words((BUILD / "program/loader_pads.bin").read_bytes()):
                for k in range(4):
                    P[k].append(w[k])
            extra, _ = start.pad_words(start.header(now, head[2], F["base"], F["entry"], 1, F["packed"] + len(whole) - len(code) - len(later), later), now, later)
            if [list(x) for x in start.read(movie)[0]] != [P[k] + list(extra[k]) for k in range(4)]:
                bad.append(f"{movie.name}: not the same game")
    return bad


def check(folder):
    """nothing of the cartridge, of the WAD, of a finished input or of this PC may be inside"""
    rom, wad = config.get("rom").read_bytes(), config.get("wad").read_bytes()
    home = [str(pathlib.Path.home()).lower(), pathlib.Path.home().name.lower(), *(str(config.get(n).parent).lower().replace("\\", s) for n in ("rom", "wad", "decomp") for s in "\\/")]
    # 48 bytes that also stand in the cartridge or the WAD, at places that are a multiple of 16 there. Repeated values and tables that only count up do not count
    known = {d[i:i + 48] for d in (rom, wad) for i in range(0, len(d) - 48, 16) if len(set(d[i:i + 48])) > 12 and len({b - a & 255 for a, b in zip(d[i:i + 47], d[i + 1:i + 48])}) > 4}
    bad = []
    for f in sorted(folder.rglob("*")):
        if not f.is_file():
            continue
        d, name = f.read_bytes(), f.relative_to(folder).as_posix()
        if f.suffix.lower() in (".z64", ".wad", ".state", ".rom") or f.suffix in (".n64replay", ".m64") and f.parent.name != "episodes":
            bad.append(f"{name}: this kind of file must not be in")
        if name.startswith("python/") and f.suffix != ".zip":
            continue
        hits = [i for i in range(0, max(0, len(d) - 48)) if d[i:i + 48] in known]
        if hits:
            bad.append(f"{name}: {len(hits)} places like in the cartridge or the WAD, first at {hits[0]:#x}")
        low = d.lower()
        for h in home:
            for v in (h.encode(), h.encode("utf-16le")):
                if v in low:
                    bad.append(f"{name}: has the text {h!r} of this PC")
    return bad


def pack(folder):
    file = folder.with_suffix(".zip") if "." not in folder.name else folder.parent / (folder.name + ".zip")
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file():
                i = zipfile.ZipInfo(f"{folder.name}/{f.relative_to(folder).as_posix()}", (2026, 12, 30, 12, 0, 0))
                i.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(i, f.read_bytes())
    return file


def scan(path):
    exe = pathlib.Path(r"C:\Program Files\Windows Defender\MpCmdRun.exe")
    r = subprocess.run([str(exe), "-Scan", "-ScanType", "3", "-File", str(path), "-DisableRemediation"], capture_output=True, text=True)
    v = subprocess.run(["powershell", "-NoProfile", "-Command", "$s = Get-MpComputerStatus; $s.AMProductVersion + ' ' + $s.AntivirusSignatureVersion"], capture_output=True, text=True).stdout.strip()
    return r.returncode, f"Microsoft Defender, program and signatures {v}: " + " ".join(r.stdout.split())


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--version", default="1.1"), a.add_argument("--no-scan", action="store_true")
    a = a.parse_args()
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    folder = OUT / f"Coin-Operated-{a.version}-n64"
    folder.mkdir()
    fill(folder)
    bad = check(folder) + look_into(folder)
    if bad:
        raise SystemExit("NOT GOOD FOR A RELEASE:\n" + "\n".join(bad))
    print("nothing of the cartridge, of DOOM.WAD or this PC is inside")
    files = [pack(folder), folder / "play.exe", folder / "n64.dll", *sorted((folder / "episodes").iterdir())]
    lines = [f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(OUT).as_posix()}" for f in files]
    print(files[0].name, files[0].stat().st_size, "bytes")
    (OUT / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", newline="\n")
    print("\n".join(lines))
    if not a.no_scan:
        code, text = scan(OUT)
        print("scan:", code, text)
        (OUT / "virus-scan.txt").write_text(text.replace(str(OUT), "the release folder") + "\n")
        if code:
            raise SystemExit("the virus scan did not come out clean")


if __name__ == "__main__":
    main()
