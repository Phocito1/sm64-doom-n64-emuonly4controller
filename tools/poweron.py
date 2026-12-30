"""The whole way from power-on, controller input only, nothing written to memory: start, glitch, loading, our game. Then a script of inputs (as in run.py) and pictures.

    python tools/poweron.py [--file build/coin-operated.n64replay] [--input "..."] [--frames 300] [--shots 60,200] [--name power]
"""
import argparse
import hashlib
import json
import time

import emu
import run


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--file", default=str(emu.FILE)), p.add_argument("--input", default="0:0,0 60:0,0,S 64:0,0"), p.add_argument("--frames", type=int, default=300), p.add_argument("--shots", default="50,200,300,900"), p.add_argument("--name", default="power")
    a = p.parse_args()
    e = emu.Emu(a.file)
    S, t = json.loads((emu.BUILD / "symbols.json").read_text()), time.time()
    box = S["mailbox"]
    print("input file", hashlib.sha1(open(a.file, "rb").read()).hexdigest(), e.count, "controller reads")
    while not e.u32(box):
        e.frame()
        if e.u32(emu.FAULTED):
            raise SystemExit(f"crashed at video frame {e.vi}, read {e.polls}")
        if e.vi % 2000 == 0:
            print(f"video frame {e.vi}, read {e.polls}, {time.time() - t:.0f} s", flush=True)
        assert e.vi < 40000
    words = run.script(a.input)
    print(f"our game runs at video frame {e.vi} ({e.vi / emu.RATE:.2f} s after power-on), damaged reads {e.u32(box + 4)}, {time.time() - t:.0f} s of work", flush=True)
    shots = {int(x) for x in a.shots.split(",")}
    first, there = e.u32(box), None
    while e.u32(box) < first + a.frames or not there:
        f = e.u32(box)
        e.hold(words[min(f - first, len(words) - 1)])
        e.frame()
        assert not e.u32(emu.FAULTED), "crashed in our game"
        if e.u32(box) != f and e.u32(box) - first in shots:
            e.shot(emu.BUILD / f"{a.name}_{e.u32(box) - first}.png")
        if not there and e.u32(box + 32):
            assert e.u32(box + 32) == 1, "the stream broke off"
            there = e.vi
            print(f"all worlds are there at video frame {e.vi} ({e.vi / emu.RATE:.2f} s), game frame {e.u32(box) - first}, damaged reads {e.u32(box + 4)}", flush=True)
    print(f"{e.u32(box) - first} game frames later still running, video frame {e.vi}, world {e.info['levels'][e.u32(S['game'] + 4)]}, state {e.u32(S['game'])}")


if __name__ == "__main__":
    main()