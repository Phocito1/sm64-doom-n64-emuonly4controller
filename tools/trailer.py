"""The trailer: scenes of plays that tools/bot.py and others recorded with controller input only, joined to one 1920x1080 film with all four controllers in the picture.
All worlds have our own song (build.py --episode N --own-song --pads --out build/song/epN). Each scene goes on in the song where the last one stopped, so the music never jumps.

    python tools/trailer.py record NAME ..   the robot plays these levels, controller input only -> build/trailer/NAME.json
    python tools/trailer.py early WAIT       the robot plays E1M1 while the other worlds still come in -> EARLY.json
    python tools/trailer.py look NAME ..     plays build/trailer/NAME.json, notes what happens and what is heard -> NAME.npz
    python tools/trailer.py song             the song alone, from the title -> song.npy
    python tools/trailer.py start            the way from power-on with four controllers, keeps a state now and then, with a small picture of each
    python tools/trailer.py states           the states at the beginning of the scenes of tools/trailer.json, the start from power-on among them
    python tools/trailer.py sheet [FIRST-LAST]   small pictures of the scenes, to look at before filming
    python tools/trailer.py film [OUT.mp4] [FIRST-LAST]   the film
A scene begins with a state from the same play, so that the film does not need hours. The plays themselves got nothing but controller input.
"""
import ctypes as C
import json
import os
import pathlib
import struct
import subprocess
import sys
import time

import config

ROOT = pathlib.Path(__file__).resolve().parent.parent
HERE = ROOT / "build/trailer"


def song_file(name, kind="n64replay"):
    """the input file of a play: its name says the episode, EARLY and TEN are in the first"""
    return ROOT / f"build/song/ep{name[1] if name[:1] == 'E' and name[1:2].isdigit() else 1}/coin-operated.{kind}"


def scenes():
    return json.loads((ROOT / "tools/trailer.json").read_text(encoding="utf-8"))


NAME = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] in ("look", "states", "record") else ""  # one process plays one input file
if len(sys.argv) > 2 and sys.argv[1] in ("scene", "sheet") and sys.argv[2].isdigit():
    NAME = scenes()[int(sys.argv[2])].get("play", "")
os.environ["COIN_FILE"], os.environ["COIN_WAD"] = str(song_file(NAME)), str(config.get("freedoom"))

import numpy as np

import bot
import emu

RATE, BEATS = 48000, 132
BAR = RATE * 240 // BEATS  # sound samples in one bar


def game(file=None):
    """a run.Game right after the load, as the robot had it"""
    return bot.Game()


def play(g, words):
    g.e.feed([0] * int(g.first - g.e.count) + words + [0] * 400)


def open_play(name):
    """the emulator where a recording begins, with the recording as its input"""
    record = json.loads((HERE / f"{name}.json").read_text())
    if "began" in record:  # it follows the start from power-on without a cut
        g = bot.Game.__new__(bot.Game)
        g.e = e = emu.Emu(song_file("", "m64"))
        g.S, g.O, g.sound = json.loads((ROOT / "build/symbols.json").read_text()), bot.offsets(), None
        g.box = g.S["mailbox"]
        e.load(sorted((HERE / "start").glob("078*.state"))[0]), e.fast()
        while e.vi < record["began"]:
            e.frame()
        g.first = e.polls
        assert g.first - e.count == record["first"]
    else:
        g = bot.Game()
    assert record["payload_sha1"] == g.e.info["payload_sha1"], "recorded with another build"
    words = [int(w, 16) for w in record["words"]]
    play(g, words)
    return g, words


def record(name):
    """no cheat: the robot has four lives and only controller input. The recording goes on for a while after the end"""
    if not (ROOT / f"build/bot_{json.loads((song_file(name).parent / 'info.json').read_text())['game'][:12]}.state").exists():
        bot.Game()
    log = open(HERE / f"{name}.txt", "w")
    subprocess.run([sys.executable, str(ROOT / "tools/bot.py"), name, "--skill", "1", "--lives", "3", "--frames", "6500", "--record", str(HERE / f"{name}.json"), "--name", f"trailer/{name}"], stdout=log, stderr=log)
    print(next((x for x in (HERE / f"{name}.txt").read_text(errors="replace").splitlines()[::-1] if x.startswith(name)), name + " broke")[:160], flush=True)


def look(name):
    record = json.loads((HERE / f"{name}.json").read_text())
    g, words = open_play(name)
    e, O, S = g.e, g.O, g.S
    at = {n: S["game"] + O["Game." + n] for n in ("state", "number", "time", "foesDone", "exit", "paused")}
    rows, sound = [], []
    MOB, body = O["Mob"], O["Mob.body"]
    while int(e.polls - g.first) < len(words):
        row = [e.vi, int(e.polls - g.first), *(e.u32(at[n]) & 0xFF if n == "state" else e.u32(at[n]) for n in ("state", "number", "time", "foesDone"))]
        p = e.read(S["player"], O["Player"])
        x, y = struct.unpack_from(">2f", p, O["Player.body"])
        yaw, health = struct.unpack_from(">h", p, O["Player.yaw"])[0], struct.unpack_from(">h", p, O["Player.health"])[0]
        n = e.u32(S["mobsUsed"])
        near = 0
        if n and e.vi % 4 == 0:
            m = np.frombuffer(e.read(S["mobs"], n * MOB), np.uint8).reshape(n, MOB)
            f = lambda o: m[:, o:o + 4].copy().view(">f4")[:, 0].astype(float)
            kind, state = m[:, O["Mob.kind"]], m[:, O["Mob.state"]]
            dx, dy = f(body) - x, f(body + 4) - y
            d, a = np.hypot(dx, dy), np.abs((np.arctan2(dy, dx) / np.pi * 0x8000 - yaw + 0x8000) % 0x10000 - 0x8000)
            near = int(((state >= bot.CHASE) & (state <= bot.HURT) & (kind >= bot.KIND["TROOPER"]) & (kind <= bot.KIND["BOSS_BOWSER"]) & (d < 2600) & (a < 0x1700)).sum())
        rows.append(row + [yaw, health, p[O["Player.weapon"]], near])
        e.frame()
        g.check()
        sound.append(e.pcm())
    sizes = np.array([len(s) for s in sound])
    np.savez(HERE / f"{name}.npz", rows=np.array(rows), sizes=sizes, sound=np.concatenate(sound).astype(np.int16))
    print(name, len(rows), "video frames,", rows[-1][5], "foes, end", record["result"], flush=True)


def song():
    g, sound = bot.Game(), []
    e = g.e
    e.feed([0] * 20000)
    for _ in range(int(160 * emu.RATE)):
        e.frame()
        sound.append(e.pcm())
    np.save(HERE / "song.npy", np.concatenate(sound).astype(np.int16))


def early(wait, frames):
    """the robot begins while controllers 2 to 4 still send the other worlds: from power-on to the first world without a cut"""
    import argparse
    g = bot.Game.__new__(bot.Game)
    g.e = e = emu.Emu(song_file("", "m64"))
    g.S = json.loads((ROOT / "build/symbols.json").read_text())
    e.load(sorted((HERE / "start").glob("078*.state"))[0]), e.fast()
    g.box, g.sound, g.words, g.O = g.S["mailbox"], None, [], bot.offsets()
    while not e.u32(g.box):
        e.frame()
    g.first, began = e.polls, e.vi
    for _ in range(wait):
        g.tick(0)
    r = bot.Robot(g, argparse.Namespace(quiet=True, name="early", lives=0, frames=frames, trace=0, shots=0, god=False, secret=False, resume=False, carry=0, on=0, skill=1, level="E1M1"))
    r.restarted = False
    result = r.play(0, "E1M1", 1, len(e.info["levels"]))
    for _ in range(30):
        g.tick(0)
    (HERE / "EARLY.json").write_text(json.dumps(dict(level="E1M1", result=result, began=began, first=int(g.first - e.count), payload_sha1=e.info["payload_sha1"], words=[f"{w:08x}" for w in g.record()])))
    print("early:", result, "stream state", e.u32(g.box + 32), "reads", len(g.record()))


def where_in_song(name, song, loop):
    """for each video frame of a recording the place in the song (samples), or -1 outside of a world"""
    z = np.load(HERE / f"{name}.npz")
    rows, ends = z["rows"], np.concatenate([[0], np.cumsum(z["sizes"])])
    mono = z["sound"].astype(np.float32).sum(1)
    base = song[: loop + 12 * RATE].astype(np.float32).sum(1)
    out = np.full(len(rows), -1)
    playing = (rows[:, 2] == 1) & (rows[:, 4] > 0)
    # the song starts anew with every world: one piece of sound after each start says where it is
    begins = [i for i in range(1, len(rows)) if playing[i] and (not playing[i - 1] or rows[i, 4] < rows[i - 1, 4])]
    for i, stop in zip(begins, begins[1:] + [len(rows)]):
        found = []
        for more in (150, 400, 700):
            a = ends[min(i + more, len(rows) - 1)]
            piece = mono[a:a + 5 * RATE]
            if len(piece) < 5 * RATE:
                continue
            n = 1 << int(np.ceil(np.log2(len(base) + len(piece))))
            r = np.fft.irfft(np.fft.rfft(base, n) * np.conj(np.fft.rfft(piece, n)), n)[: len(base) - len(piece)]
            k = int(np.argmax(r))
            found.append(((k - (a - ends[i])) % loop, r[k] / np.sqrt((piece ** 2).sum() * (base[k:k + len(piece)] ** 2).sum())))
        if found:
            shift, sure = max(found, key=lambda f: f[1])
            print(f"  {name} from frame {i}: song at {shift / RATE:.3f} s, {sure:.2f} sure, all {[(round(a / RATE, 3), round(float(b), 2)) for a, b in found]}")
            out[i:stop] = (shift + ends[i:stop] - ends[i]) % loop
    out[~playing] = -1
    return rows, ends, out


def loop_length(song):
    m = song.astype(np.float32).sum(1)
    piece, near = m[20 * RATE:30 * RATE], int(40 * BAR)
    k = [float((m[20 * RATE + near + d:30 * RATE + near + d] * piece).sum()) for d in range(-3000, 3000)]
    return near - 3000 + int(np.argmax(k))


def where(name):
    """rows, ends of the sound of each video frame, place in the song (samples after its first beat)"""
    f = HERE / f"{name}.where.npz"
    z = np.load(HERE / f"{name}.npz")
    if not f.exists() or f.stat().st_mtime < (HERE / f"{name}.npz").stat().st_mtime:
        song = np.load(HERE / "song.npy")
        loop = loop_length(song)
        rows, ends, at = where_in_song(name, song, loop)
        np.savez(f, at=at, loop=loop)
    w, o = np.load(f), int(json.loads((HERE / "origin.json").read_text()))
    ends = np.concatenate([[0], np.cumsum(z["sizes"])])
    good = w["at"] >= 0
    k = int(np.flatnonzero(good)[0])  # the same song goes on from the title to the end, so one place is enough
    return z["rows"], ends, (w["at"][k] - o + ends[: len(good)] - ends[k]) % int(w["loop"]), int(w["loop"])


def origin():
    """the first beat of the song, heard on the title after the start from power-on"""
    song = np.load(HERE / "song.npy")
    loop = loop_length(song)
    rows, ends, at = where_in_song("EARLY", song, loop)
    sound = np.abs(np.load(HERE / "EARLY.npz")["sound"].astype(int)).max(1)
    loud = int(np.flatnonzero(sound > 1500)[0])
    k = int(np.flatnonzero(at >= 0)[0])
    o = int((at[k] - ends[k] + loud) % loop)
    (HERE / "origin.json").write_text(json.dumps(o))
    print(f"loop {loop / RATE:.3f} s, first beat {loud / RATE:.3f} s after the recording begins, at {o / RATE:.3f} s of song.npy")


def windows(name, bar, bars, most=4):
    """pieces of a recording that begin with this bar of the song: score, first row, last row"""
    rows, ends, at, loop = where(name)
    want, long, out = bar * BAR % loop, bars * BAR, []
    crossed = [i for i in range(1, len(at)) if (at[i - 1] - want) % loop > loop // 2 >= (at[i] - want) % loop]
    for i in crossed:
        j = int(np.searchsorted(ends, ends[i] + long))
        if j >= len(rows):
            continue
        r = rows[i:j]
        if (r[:, 2] != 1).any() or r[0, 4] < 40 or r[:, 7].min() <= 0:
            continue
        spin = np.abs((np.diff(r[:, 6]) + 0x8000) % 0x10000 - 0x8000).mean()
        out.append((round(4.0 * (r[-1, 5] - r[0, 5]) + 1.5 * r[::4, 9].mean() - spin / 150, 2), i, j))
    return sorted(out, reverse=True)[:most]


def start():
    e = emu.Emu(song_file("", "m64"))
    box, fast, after = json.loads((ROOT / "build/symbols.json").read_text())["mailbox"], False, 0
    (HERE / "start").mkdir(exist_ok=True)
    while after < 40:
        if not fast and e.polls >= e.info["loader"]:
            e.fast()
            fast = True
            print("our loader begins at", e.vi, flush=True)
        if e.u32(box):
            after += 1
            if after == 1:
                print("our game begins at", e.vi, "read", e.polls, flush=True)
        if e.vi % 150 == 0 or 7040 < e.vi and e.vi % 30 == 0:
            if e.vi > 300:
                e.finish_picture()
            e.save(HERE / f"start/{e.vi:05}.state"), e.shot(HERE / f"start/{e.vi:05}.png")
        e.frame()
        assert not e.u32(emu.FAULTED), "crashed"


class Letters:
    """text drawn by Windows, as a mask to mix into a picture"""

    def __init__(self):
        self.g, self.u, self.made = C.windll.gdi32, C.windll.user32, {}
        for f in ("CreateCompatibleDC", "CreateDIBSection", "SelectObject", "CreateFontW"):
            getattr(self.g, f).restype = C.c_void_p
        self.g.CreateCompatibleDC.argtypes = [C.c_void_p]
        self.g.CreateDIBSection.argtypes = [C.c_void_p, C.c_void_p, C.c_uint, C.c_void_p, C.c_void_p, C.c_uint]
        self.g.SelectObject.argtypes = [C.c_void_p, C.c_void_p]
        self.g.GetTextExtentPoint32W.argtypes = [C.c_void_p, C.c_wchar_p, C.c_int, C.c_void_p]
        self.g.SetTextColor.argtypes = self.g.SetBkMode.argtypes = [C.c_void_p, C.c_int]
        self.u.DrawTextW.argtypes = [C.c_void_p, C.c_wchar_p, C.c_int, C.c_void_p, C.c_uint]

    def mask(self, w, h, lines):
        """lines: (text, height of a letter and place of the top as parts of the picture's height)"""
        key = (w, h, tuple(lines))
        if key not in self.made:
            dc, bits = self.g.CreateCompatibleDC(None), C.c_void_p()
            info = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
            self.g.SelectObject(dc, self.g.CreateDIBSection(dc, info, 0, C.byref(bits), None, 0))
            self.g.SetTextColor(dc, 0xFFFFFF), self.g.SetBkMode(dc, 1)
            for text, size, top in lines:
                # pictures of the console are not 4:3 in their pixels: the width of the letters makes up for it
                for _ in range(2):  # the second time smaller, if the line is too long
                    self.g.SelectObject(dc, C.c_void_p(self.g.CreateFontW(-int(size * h), int(size * h * 0.5 * (w / h) / (4 / 3)), 0, 0, 700, 0, 0, 0, 1, 0, 0, 4, 0, "Segoe UI")))
                    wide = (C.c_long * 2)()
                    self.g.GetTextExtentPoint32W(dc, text, len(text), wide)
                    size *= min(1, 0.88 * w / max(1, wide[0]))
                self.u.DrawTextW(dc, text, -1, (C.c_long * 4)(0, int(top * h), w, h), 0x1 | 0x100)
            self.g.GdiFlush()
            a = np.ctypeslib.as_array(C.cast(bits, C.POINTER(C.c_uint8)), (h, w, 4))[:, :, 1].astype(np.float32) / 255
            shade = a.copy()
            r = max(2, h // 240)
            for d in range(1, r + 1):  # a dark edge around the letters, so that they can be read on every picture
                for axis in (0, 1):
                    shade = np.maximum(shade, np.maximum(np.roll(shade, 1, axis), np.roll(shade, -1, axis)))
            rows = np.flatnonzero(shade.max(1) > 0)
            self.made[key] = (slice(rows[0], rows[-1] + 1), a[rows[0]:rows[-1] + 1, :, None], shade[rows[0]:rows[-1] + 1, :, None])
        return self.made[key]

    def put(self, picture, lines, strength=1.0):
        """picture: h x w of 0xAARRGGBB"""
        h, w = picture.shape
        rows, a, shade = self.mask(w, h, lines)
        part = picture[rows].view(np.uint8).reshape(-1, w, 4)
        x = part[:, :, :3] * (1 - 0.85 * strength * shade)
        part[:, :, :3] = np.minimum(x + (255 * strength) * a, 255).astype(np.uint8)


def place(s):
    """first and last row of a scene of a recording, and the sound samples to leave out of the first"""
    rows, ends, at, loop = where(s["play"])
    want = s["bar"] * BAR % loop
    i = s.get("row")
    if i is None and s["play"] == "EARLY":
        i = next(k for k in range(1, len(at)) if (at[k - 1] - want) % loop > loop // 2 >= (at[k] - want) % loop)
    if i is None:
        i = windows(s["play"], s["bar"], s["bars"], 1)[0][1]
    skip = int((want - at[i - 1]) % loop)  # the bar begins inside of row i - 1
    begin = ends[i - 1] + skip
    j = int(np.searchsorted(ends, begin + s["bars"] * BAR))
    return i - 1, j, skip, rows


def states(only=None):
    """one pass over each recording, keeps a state shortly before each of its scenes"""
    want = {}
    for n, s in enumerate(scenes()):
        if "play" in s and s["play"] != "EARLY" and (only is None or s["play"] == only):
            want.setdefault(s["play"], []).append((place(s)[0], n))
    if only is None:
        jobs, todo = [], list(want)
        while todo or jobs:
            while todo and len(jobs) < 6:
                jobs.append(subprocess.Popen([sys.executable, __file__, "states", todo.pop(0)]))
            jobs = [j for j in jobs if j.poll() is None]
            time.sleep(0.3)
        return
    g, words = open_play(only)
    (HERE / f"{only}.first").write_text(str(int(g.first)))
    rows = np.load(HERE / f"{only}.npz")["rows"]
    for i, n in sorted(want[only]):
        while g.e.vi < rows[i][0] - 160:
            g.e.frame()
        g.e.finish_picture()
        assert g.e.vi < rows[i][0], f"{only}: no room for a state before row {i}"
        g.e.save(HERE / f"{only}_{i}.state")
    print(only, "states kept", flush=True)


def scene(n, out, upscale, every=1):
    """a child process: plays scene n and gives (picture, sound, pads, seconds since the scene began, scene) to out"""
    s = scenes()[n]
    file = song_file(s.get("play", ""), "m64" if "state" in s or s.get("play") == "EARLY" else "n64replay")
    if "card" in s:
        total, piece = int(s["seconds"] * 60), RATE // 60
        sound = np.zeros((total * piece, 2), np.int16)
        if "bar" in s:  # the song goes on and fades
            w = np.load(HERE / "EARLY.where.npz")
            at = (int(json.loads((HERE / "origin.json").read_text())) + s["bar"] * BAR) % int(w["loop"])
            fade = np.clip(np.linspace(s["seconds"] / 3, 0, len(sound)), 0, 1)[:, None]
            sound = (np.load(HERE / "song.npy")[at:at + len(sound)] * fade).astype(np.int16)
        for k in range(total):
            out(np.full((960, 1280), 0xFF000000, np.uint32), sound[k * piece:(k + 1) * piece], (0, 0, 0, 0), k / 60, s)
        return
    e = emu.Emu(file, upscale=upscale)
    code, skip, left = e.info["loader"], 0, None
    if "state" in s:
        e.load(HERE / f"start/{s['state']}.state")
        first, last = e.vi, e.vi + s["frames"]
        if e.polls >= code:
            e.fast()
    else:
        record = json.loads((HERE / f"{s['play']}.json").read_text())
        words = np.array([int(w, 16) for w in record["words"]] + [0] * 400, np.uint32)
        i, j, skip, rows = place(s)
        first, last, left = int(rows[i][0]), int(rows[min(j, len(rows) - 1)][0]) + 1, int(s["bars"] * BAR)
        if s["play"] == "EARLY":
            e.load(sorted((HERE / "start").glob("078*.state"))[0])
            begin = e.count + record["first"]
            if s.get("from_black"):  # from the end of the load: what is before the first beat is shown too
                left, skip, first = left + skip + int(np.load(HERE / "EARLY.npz")["sizes"][:i].sum()), 0, int(rows[0][0])
        else:
            begin = int(json.loads((HERE / f"{s['play']}.first").read_text()))
            e.load(HERE / f"{s['play']}_{i}.state")
        e.fast()
        e.feed(np.concatenate([e.pads[0][e.count:begin], np.zeros(max(0, begin - max(len(e.pads[0]), e.count)), np.uint32), words]) if len(e.pads[0]) > e.count else np.concatenate([np.zeros(begin - e.count, np.uint32), words]))
        live = np.concatenate([np.zeros(begin, np.uint32), words])
    t = 0
    while e.vi < first:
        e.frame(), e.pcm()
    while e.vi < last and left != 0:
        if e.polls >= code:
            e.fast()
        e.frame()
        assert not e.u32(emu.FAULTED), "crashed"
        sound = e.pcm()
        if skip:
            sound, skip = sound[skip:], max(0, skip - len(sound))
        if left is not None:
            sound = sound[:left]
            left -= len(sound)
        if not len(sound):
            continue
        k = e.polls - 1
        one = live if "play" in s else e.pads[0]
        pads = [int(x[k]) if 0 <= k < len(x) else 0 for x in (one, *e.pads[1:])]
        size = e.d.n64_image(e.pixels, len(e.pixels))
        w, h = size >> 16, size & 0xFFFF
        out(np.ctypeslib.as_array(e.pixels)[:w * h].reshape(h, w).copy() if h > 100 < w else np.full((960, 1280), 0xFF000000, np.uint32), sound, pads, t / RATE, s)
        t += len(sound)


def film_scene(n):
    pipe = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)  # what the emulator prints must not get into the film
    letters = Letters()

    def out(picture, sound, pads, t, s):
        picture = picture | 0xFF000000
        for c in s.get("captions", []):
            a, b = c.get("from", 0.0), c.get("to", 1e9)
            if a <= t < b:
                letters.put(picture, [(c["text"], c.get("size", 0.065), c.get("top", 0.8))], min(1, (t - a) / 0.15 + 0.1, (b - t) / 0.15 + 0.1))
        for text, size, top in s.get("card", []):
            letters.put(picture, [(text, size, top)], min(1, t / 0.4 + 0.02, max(0.02, (s["seconds"] - t) / 0.4)))
        text = (s["big"] + "\t" + s["small"]).encode("utf-16le")
        pipe.write(struct.pack("<8I", picture.shape[1], picture.shape[0], len(sound), len(text), *pads))
        pipe.write(picture.tobytes()), pipe.write(np.ascontiguousarray(sound, np.int16).tobytes()), pipe.write(text)

    scene(n, out, 4)
    pipe.flush()


def chosen(text):
    a, b = (text.split("-") + [text])[:2] if text else (0, len(scenes()) - 1)
    return range(int(a), int(b) + 1)


def film(path, which, quality):
    t, log = time.time(), open(str(path) + ".txt", "w")
    enc = subprocess.Popen([str(config.get("enc")), str(path), quality], stdin=subprocess.PIPE, stdout=log, stderr=log)
    for n in which:
        code = subprocess.run([sys.executable, __file__, "scene", str(n)], stdout=enc.stdin).returncode
        print(f"scene {n}: {code}, {time.time() - t:.0f} s of work, {pathlib.Path(path).stat().st_size / 1e6 if pathlib.Path(path).exists() else 0:.1f} MB so far", flush=True)
        assert code == 0
    enc.stdin.close()
    print("encoder", enc.wait(), f"{pathlib.Path(path).stat().st_size / 1e6:.1f} MB")


def sheet(n):
    import png
    pics, times = [], []

    def out(picture, sound, pads, t, s):
        if len(pics) <= t / 0.6 and len(pics) < 12:
            y, x = np.linspace(0, picture.shape[0] - 1, 120).astype(int), np.linspace(0, picture.shape[1] - 1, 160).astype(int)
            p = picture[y][:, x]
            pics.append(np.stack([p >> 16 & 255, p >> 8 & 255, p & 255], 2).astype(np.uint8))

    scene(n, out, 0)
    pics += [np.zeros((120, 160, 3), np.uint8)] * (12 - len(pics))
    png.write(HERE / f"sheet_{n:02}.png", np.hstack(pics))


if __name__ == "__main__":
    HERE.mkdir(parents=True, exist_ok=True)
    what, more = sys.argv[1], sys.argv[2:]
    if what in ("look", "record") and len(more) > 1:
        jobs, todo = [], list(more)
        while todo or jobs:
            while todo and len(jobs) < 6:
                jobs.append(subprocess.Popen([sys.executable, __file__, what, todo.pop(0)]))
            jobs = [j for j in jobs if j.poll() is None]
            time.sleep(0.3)
    elif what == "look":
        look(more[0])
    elif what == "record":
        record(more[0])
    elif what == "song":
        song()
    elif what == "start":
        start()
    elif what == "states":
        states(more[0] if more else None)
    elif what == "scene":
        film_scene(int(more[0]))
    elif what == "film":
        film(ROOT / more[0], chosen(more[1] if len(more) > 1 else ""), more[2] if len(more) > 2 else "22")
    elif what == "sheet" and more and more[0].isdigit():
        sheet(int(more[0]))
    elif what == "sheet":
        import png
        jobs, todo = [], [n for n in chosen(more[0].strip("[]") if more else "")]
        every = list(todo)
        while todo or jobs:
            while todo and len(jobs) < 6:
                jobs.append(subprocess.Popen([sys.executable, __file__, "sheet", str(todo.pop(0))]))
            jobs = [j for j in jobs if j.poll() is None]
            time.sleep(0.2)
        png.write(HERE / "sheet.png", np.vstack([png.read(HERE / f"sheet_{n:02}.png") for n in every]))
    elif what == "origin":
        origin()
    elif what == "windows":
        for n in more[2:]:
            print(n, windows(n, int(more[0]), int(more[1])))
    elif what == "early":
        early(int(more[0]), 2000)
