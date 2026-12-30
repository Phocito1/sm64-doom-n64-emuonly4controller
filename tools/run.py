"""Quick test: from the saved state before the loader, loads the payload through the controllers in fast mode, then runs a script of inputs and takes pictures.

    python tools/run.py [--frames 300] [--shots 60,120] [--input "0:0,80 60:0,0,Z"] [--name test]
--level E1M5 starts that level, --at x,y,angle puts the player somewhere, --god keeps the health up: these write to memory, for tests only.
input: game frame : stick x, stick y, buttons (A B Z S U D L R = d-pad up.., l r = shoulders, u d < > = C buttons). Frames count from the first frame of our game loop, 30 per second.
"""
import argparse
import json
import sys
import time

import numpy as np

import emu

BUTTONS = {"A": 0x8000, "B": 0x4000, "Z": 0x2000, "S": 0x1000, "U": 0x800, "D": 0x400, "L": 0x200, "R": 0x100, "l": 0x20, "r": 0x10, "u": 8, "d": 4, "<": 2, ">": 1}


YAW = 64  # offset in struct Player, the health follows


def word(text):
    x, y, *b = text.split(",")
    return sum(BUTTONS[c] for c in "".join(b)) << 16 | (int(x) & 255) << 8 | int(y) & 255


def script(text):
    out = []
    for part in text.split():
        at, w = part.split(":")
        at = int(at)
        out += [out[-1] if out else 0] * (at - len(out)) + [word(w)]
    return out


class Game:
    """our game, running"""
    def __init__(self, file=emu.FILE, state=emu.BUILD / "loader.state", quiet=False, upscale=0):
        self.e = e = emu.Emu(file, upscale=upscale)
        self.S = json.loads((emu.BUILD / "symbols.json").read_text())
        e.load(state)
        e.fast()
        t = time.time()
        self.box = self.S["mailbox"]
        n = 0
        while not e.u32(self.box):
            e.frame()
            self.check()
            n += 1
            assert n < 3000, "our loop did not start"
        self.sound = None  # a list collects what is heard
        title = e.vi
        self.arrive()
        self.first = e.polls
        if not quiet:
            print(f"title at video frame {title} ({title / emu.RATE:.1f} s after power-on), all worlds there at {e.vi} ({e.vi / emu.RATE:.1f} s), damaged reads {e.u32(self.box + 4)}, {time.time() - t:.1f} s of work")

    def arrive(self):
        """until the last world has come in. From then on the game reads its controllers once per picture"""
        for n in range(12000):
            if self.e.u32(self.box + 32):
                break
            self.e.frame()
            self.check()
        assert self.e.u32(self.box + 32) == 1, "the stream broke off"
        self.step(2)

    def check(self):
        if self.e.u32(emu.FAULTED):
            import crash
            crash.report(self.e, self.S)
            raise SystemExit("THE GAME CRASHED")

    @property
    def frames(self): return self.e.u32(self.box)

    def write(self, name, offset, value):
        f = self.e.wf32 if isinstance(value, float) else self.e.w32
        f(self.S[name] + offset, value)

    def level_names(self): return self.e.info["levels"]

    def start(self, number, skill=1):
        """from the title into a level, by writing to memory"""
        for offset, value in ((0, 0), (4, number), (8, skill), (12, 0), (56, 0)):  # state, number, skill, time, line of the menu
            self.write("game", offset, value)
        self.now([0] * 6 + [0x1000 << 16] * 3 + [0])
        for _ in range(400):  # until the level has begun
            if self.e.u32(self.S["game"]) == 1 and self.e.u32(self.S["game"] + 12):
                return
            self.step()
        raise RuntimeError("the level did not begin")

    def now(self, words):
        """inputs from the next frame on"""
        self.e.feed([0] * int(self.e.polls - self.e.count) + list(words))

    def inputs(self, words): self.e.feed([0] * int(self.first - self.e.count) + list(words))

    def step(self, n=1):
        """n frames of our game loop"""
        goal = self.frames + n
        waited = 0
        while self.frames < goal:
            self.e.frame()
            if self.sound is not None:
                self.sound.append(self.e.pcm())
            self.check()
            waited += 1
            assert waited < 60 * n + 600, "the game loop stands still"


def wav(path, sound):
    import wave
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(48000)
        w.writeframes(np.concatenate(sound).astype("<i2").tobytes())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--frames", type=int, default=120), p.add_argument("--shots", default="60"), p.add_argument("--input", default="0:0,0"), p.add_argument("--name", default="test"), p.add_argument("--upscale", type=int, default=0)
    p.add_argument("--level"), p.add_argument("--skill", type=int, default=1), p.add_argument("--at"), p.add_argument("--god", action="store_true"), p.add_argument("--sound")
    a = p.parse_args()
    g = Game(upscale=a.upscale)
    if a.level:
        g.start(g.e.info["levels"].index(a.level), a.skill)
    if a.at:
        x, y, angle = map(float, a.at.split(","))
        g.write("player", 0, x), g.write("player", 4, y), g.write("player", YAW, int(angle / 360 * 65536) << 16 | 100)
    g.now(script(a.input) + [script(a.input)[-1]] * a.frames)
    shots, t, v0, f0 = {int(x) for x in a.shots.split(",")}, time.time(), g.e.vi, g.frames
    g.sound = [] if a.sound else None
    for i in range(1, a.frames + 1):
        if a.god:
            g.write("player", YAW, g.e.u32(g.S["player"] + YAW) & 0xFFFF0000 | 100)
        g.step()
        if i in shots:
            g.e.shot(emu.BUILD / f"{a.name}_{i}.png")
    if a.sound:
        wav(a.sound, g.sound)
    print(f"{a.frames} game frames in {g.e.vi - v0} video frames, {(g.e.vi - v0) / (time.time() - t):.0f} video frames per second, mailbox {[g.e.u32(g.box + 4 * i) for i in range(8)]}")


if __name__ == "__main__":
    main()
