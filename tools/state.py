"""Plays the fixed start once and keeps the emulator's state just before the loader runs. Only a shortcut for testing: tests start from build/loader.state instead of power-on."""
import sys
import time

import emu

e, began = emu.Emu(), time.time()
last = None
while e.polls < e.info["loader"] - 20:
    e.frame()
    assert not e.u32(emu.FAULTED), "the game crashed"
    level = e.u16(0x8032DDF8)
    if level != last:
        print(f"frame {e.vi}, read {e.polls}, level {level}", flush=True)
        last = level
assert e.polls < e.info["loader"], e.polls
e.save(sys.argv[1] if len(sys.argv) > 1 else emu.BUILD / "loader.state")
print(f"state at frame {e.vi}, read {e.polls} of {e.count}, memory {e.u32(0x80000318):#x}, {time.time() - began:.0f} s")
