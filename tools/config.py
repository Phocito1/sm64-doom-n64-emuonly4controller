"""Where things are on this PC: config.json in the main folder (example: config.example.json). Paths may be relative to the main folder."""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
FILE = ROOT / "config.json"
NEEDS = {
    "rom": "an unmodified Super Mario 64 (US) as .z64 file", "wad": "the DOOM.WAD of Ultimate Doom", "freedoom": "freedoom1.wad of Freedoom 0.13.0, in its unpacked folder",
    "decomp": "the folder of the SM64 decompilation, built for the US version",
    "mips": "the folder with mips64-elf-gcc and its tools", "win": "the folder of sm64-doom-win, the other repository, with its build/n64.dll and build/play.exe",
    "enc": "enc.exe, the video writer of sm64-videocompiler (only for films)",
}


def get(name):
    if not FILE.exists():
        raise SystemExit("config.json is missing. Copy config.example.json to config.json and write your own paths into it.")
    v = json.loads(FILE.read_text(encoding="utf-8")).get(name)
    if not v:
        raise SystemExit(f'config.json has no "{name}": {NEEDS[name]}')
    return (ROOT / v).resolve()
