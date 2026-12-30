"""The data device with damaged reads: from the saved state before the loader, single reads and rows of them go wrong. Afterwards the whole pack in memory must be the same as in the file.

    python tools/faults.py [SEED ..]
"""
import json
import random
import subprocess
import sys

import emu
import start


def one(seed):
    r = random.Random(seed)
    share = (0, 0.002, 0.02, 0.1)[seed % 4]
    faults = sorted({i for i in range(40000) if r.random() < share} | ({q for k in range(6) for at in [r.randrange(17000)] for q in range(at, at + r.randrange(2, 300))} if seed % 4 else set()))
    e = emu.Emu(faults=faults)
    S = json.loads((emu.BUILD / "symbols.json").read_text())
    e.load(emu.BUILD / "loader.state"), e.fast()
    box, first = S["mailbox"], e.vi
    while not e.u32(box + 32):
        e.frame()
        if e.u32(box):  # controller 1 is the player's: somebody presses Start now and then while the worlds come in
            e.hold(0x10000000 if e.u32(box) > 60 and e.u32(box) % 40 < 4 else 0)
        assert not e.u32(emu.FAULTED), "crashed"
        assert e.vi < 40000, "nothing comes any more"
    info = json.loads((emu.FILE.parent / "info.json").read_text())
    _, data, _ = start.read(emu.FILE)
    raw = b"".join(data[i:i + 48] for i in range(0, len(data), 51))
    at = -(-info["first"] // 48) * 48 + 48
    want = raw[at:at + info["later"]]
    to = int.from_bytes(raw[28:32], "big")
    same = e.read(to, len(want)) == want
    good = same and e.u32(box + 32) == 1 and (e.u32(box + 4) > 0) == bool(faults)
    print(f"{'ok   ' if good else 'WRONG'} seed {seed}: {len(faults)} reads set to go wrong, {e.d.n64_device_reads()} device reads, {e.u32(box + 4)} damaged ones noticed, second part {'as in the file' if same else 'DIFFERENT'}, all there {(e.vi - first) / emu.RATE:.1f} s after the loader began, {len(want)} bytes", flush=True)
    return good


if __name__ == "__main__":
    if len(sys.argv) == 2:
        sys.exit(not one(int(sys.argv[1])))
    jobs = [subprocess.Popen([sys.executable, __file__, s]) for s in sys.argv[1:] or "0123"]
    sys.exit(any([j.wait() for j in jobs]))
