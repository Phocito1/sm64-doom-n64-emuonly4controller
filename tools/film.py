"""Films a play from power-on as a 1920x1080 MP4 with sound: the game at the left, text and all four controllers at the right, as in the Bad Apple film. Only controller input goes in: every other way
into the emulator is blocked. The video writer is the one of sm64-videocompiler.

    python tools/film.py RECORDING.json OUT.mp4 [--from 0] [--note "Played by a script."] [--slow-load]
RECORDING: made by play.exe --record or by tools/bot.py ("words": controller 1, one word per controller read, "first_read": the read that the first word belongs to).
--from: seconds after power-on at which the film begins, normally at once. While the game is loading, one frame of 20 is shown, --slow-load shows all.
Like the window, it runs in exact mode until our loader begins, then in fast mode. OUT.txt gets the log.
"""
import argparse
import hashlib
import json
import os
import pathlib
import struct
import subprocess
import time

import numpy as np

import config
import emu

ENCODER = config.get("enc")  # sm64-videocompiler/emulator/enc.cpp


def blocked(*a, **k):
    raise RuntimeError("something other than controller input was attempted")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("recording"), p.add_argument("out"), p.add_argument("--file", default=str(emu.FILE)), p.add_argument("--from", dest="begin", type=float, default=0)
    p.add_argument("--note", default=""), p.add_argument("--slow-load", action="store_true"), p.add_argument("--upscale", type=int, default=4), p.add_argument("--quality", default="84"), p.add_argument("--more", type=int, default=60)
    a = p.parse_args()
    record, file = json.loads(pathlib.Path(a.recording).read_text()), pathlib.Path(a.file).read_bytes()
    sha = hashlib.sha1(file).hexdigest()
    e = emu.Emu(a.file, upscale=a.upscale)
    if record.get("input_sha1", sha) != sha or record.get("payload_sha1", e.info["payload_sha1"]) != e.info["payload_sha1"]:
        raise SystemExit("this recording was made with another input file")
    for name in ("w32", "wf32", "load"):
        setattr(e, name, blocked)
    words, code, first, every, end = [int(w, 16) for w in record["words"]], e.info["loader"], None, e.pads[0], 1 << 40
    box = json.loads((emu.BUILD / "symbols.json").read_text())["mailbox"]  # counts the frames of our game: a recording of the robot begins with the first

    def feed(at):
        nonlocal first, every, end
        first, end = at, at + len(words)
        every = np.concatenate([e.pads[0], np.zeros(at - e.count, np.uint32), np.array(words, np.uint32)])
        e.feed(every[e.count:])

    if "first_read" in record:
        feed(record["first_read"])
    log = open(a.out + ".txt", "w", encoding="utf-8")
    if len(a.note) > 25:
        raise SystemExit(f"the note is {len(a.note) - 25} letters too long: the text would run into the controllers")

    def say(text):
        print(text, flush=True), print(text, file=log, flush=True)

    say(f"input file {sha}, recording {hashlib.sha1(pathlib.Path(a.recording).read_bytes()).hexdigest()}, {e.count} reads of start and loading, {len(words)} reads of play")
    enc = subprocess.Popen([str(ENCODER), a.out, a.quality], stdin=subprocess.PIPE, stdout=log)
    fast, loaded, there, after, t, shown = False, None, None, 0, time.time(), 0
    while after < a.more:
        polls = e.polls
        if not fast and polls >= code:
            e.fast()
            fast = True
            say(f"our loader begins: video frame {e.vi}, {e.vi / emu.RATE:.2f} s after power-on")
        if loaded is None and e.u32(box):
            loaded = e.vi
            say(f"our game begins: video frame {e.vi}, {e.vi / emu.RATE:.2f} s")
        e.frame()
        if first is None and there is None and e.u32(box + 32):  # the robot waits until all worlds are there and two pictures more (run.py)
            there = e.u32(box) + 2
        if first is None and there is not None and e.u32(box) >= there:
            feed(e.polls)
            say(f"the recording begins: video frame {e.vi}, {e.vi / emu.RATE:.2f} s, read {first}")
        if e.u32(emu.FAULTED):
            say(f"THE GAME CRASHED at video frame {e.vi}, read {e.polls}")
            break
        sound = e.pcm()
        after += e.polls >= end
        loading = fast and loaded is None
        if e.vi < a.begin * emu.RATE or (loading and not a.slow_load and e.vi % 20):
            continue
        n = e.d.n64_image(e.pixels, len(e.pixels))
        w, h = n >> 16, n & 0xFFFF
        s = e.vi / emu.RATE
        i = e.polls - 1  # the last read of this frame; controllers 2 to 4 are only needed until the game is loaded
        pads = [int(x[i]) if 0 <= i < len(x) else 0 for x in (every, *e.pads[1:])]
        what = ("Mario 64, up to the bug" if e.polls < e.info["pads_run"] else "The bug: the pads write a small loader" if e.polls < code else
                "The ports send our game" + ("" if a.slow_load else ", shown 20 times faster") if loaded is None else "Our own game in Mario 64's engine, played with pad 1")
        text = (f"Coin Operated\n{what}\tTAS, controller input only, from power-on, unmodified US game. {a.note}\nares v148, changed to follow console sound timing. Expansion Pak.\n"
                f"{int(s // 60)}:{s % 60:05.2f}  frame {e.vi}  read {e.polls}").encode("utf-16le")
        enc.stdin.write(struct.pack("<8I", w, h, len(sound), len(text), *pads))
        enc.stdin.write(memoryview(e.pixels).cast("B")[:w * h * 4])
        enc.stdin.write(sound.tobytes())
        enc.stdin.write(text)
        shown += 1
    enc.stdin.close()
    code = enc.wait()
    if "end" in record:  # of the robot: it ends on the screen after a level, where nothing moves on without a button
        import types
        import bot
        got = bot.end_state(types.SimpleNamespace(e=e, O=bot.offsets(), S=json.loads((emu.BUILD / "symbols.json").read_text())))
        say(f"the play ends {'EXACTLY AS RECORDED' if got == record['end'] else 'DIFFERENTLY, recorded: ' + str(record['end'])}: {got}")
    say(f"end: video frame {e.vi}, {e.polls} reads, {shown} frames in the film, encoder {code}, {time.time() - t:.0f} s of work")


if __name__ == "__main__":
    main()
