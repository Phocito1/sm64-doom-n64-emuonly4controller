"""Explains a crash: the game keeps the faulted thread (gFaultedThread idea of the crash screen: __osFaultedThread), we look up the names of the addresses."""
import bisect
import json
import pathlib

import compile as build

ROOT = pathlib.Path(__file__).resolve().parent.parent
CAUSES = ["interrupt", "TLB write", "TLB load", "TLB store", "address error on load", "address error on store", "bus error", "bus error", "syscall", "break", "reserved instruction", "coprocessor", "overflow", "trap", "", "floating point"]


def names(S):
    game = build.symbols(build.SM64 / "build/us/sm64.us.elf")
    table = sorted([(v, k) for k, v in {**game, **{k: v for k, v in S.items() if v >= 0x80400000}}.items() if v >= 0x80000000])
    keys = [v for v, _ in table]

    def find(a):
        i = bisect.bisect_right(keys, a) - 1
        return f"{a:#010x} {table[i][1]}+{a - table[i][0]:#x}" if i >= 0 and a - table[i][0] < 0x20000 else f"{a:#010x}"
    return find


def report(e, S):
    t, find = e.u32(0x803359B4), names(S)
    if not 0x80000000 <= t < 0x80800000:
        print("no thread:", hex(t))
        return
    reg = lambda o: e.u32(t + o)  # OSThread: context at 0x20, 64-bit registers from 0x20 (at) on
    order = ["at", "v0", "v1", "a0", "a1", "a2", "a3", "t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7", "s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7", "t8", "t9", "gp", "sp", "s8", "ra"]
    r = {n: reg(0x20 + 8 * i + 4) for i, n in enumerate(order)}
    sr, pc, cause, bad = reg(0x118), reg(0x11C), reg(0x120), reg(0x124)
    print(f"thread {reg(0x14)}: {CAUSES[cause >> 2 & 15]}, pc {find(pc)}, bad address {bad:#x}, ra {find(r['ra'])}")
    print(" ".join(f"{n}={v:08x}" for n, v in r.items()))
    print("floating point status", hex(reg(0x12C)))
    sp, seen = r["sp"], []
    for i in range(200):
        v = e.u32(sp + 4 * i) if sp + 4 * i < 0x80800000 else 0
        if 0x80246000 <= v < 0x80390000 or 0x80400000 <= v < 0x80440000:
            seen.append(find(v))
    print("on the stack:", "; ".join(seen[:14]))
