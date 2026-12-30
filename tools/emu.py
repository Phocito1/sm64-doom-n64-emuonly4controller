"""The changed ares as a Python object, for tests. Controller input goes in, memory is only read; w32 and wf32 exist for tests (research shortcuts, never part of a run)."""
import ctypes as C
import json
import os
import pathlib
import struct

import numpy as np

import config
import png
import start

BUILD = pathlib.Path(__file__).resolve().parent.parent / "build"
FILE = pathlib.Path(os.environ.get("COIN_FILE", BUILD / "coin-operated.n64replay"))  # COIN_FILE: another input file for all tests
ROM = str(config.get("rom"))
FAULTED = 0x803359B4
DRAWING = 0x8032D570  # sCurrentDisplaySPTask of Mario 64: a picture is being drawn
RATE = 59.826


class Emu:
    def __init__(self, file=FILE, expansion=1, upscale=0, faults=()):
        if upscale:
            os.environ["N64_UPSCALE"] = str(upscale)
        self.d = d = C.CDLL(str(config.get("win") / "build/n64.dll"))
        d.n64_polls.restype = C.c_uint64
        for f in ("n64_r32", "n64_r16", "n64_r8", "n64_image", "n64_sound", "n64_save_state", "n64_device_reads", "n64_port_log"):
            getattr(d, f).restype = C.c_uint32
        d.n64_ports(4)
        assert not d.n64_init(ROM.encode(), str(BUILD / "program/boot.bin").encode(), b"", expansion, 0)
        for knob, value in ((3, 32), (4, 0), (5, 5)):
            d.n64_rob_knob(C.c_int(knob), C.c_longlong(value))
        pads, data, self.info = start.read(file)
        more = json.loads((pathlib.Path(file).parent / "info.json").read_text())
        self.info |= {"payload_sha1": more["game"], "levels": more["levels"]}
        self.pads = [np.array(x, np.uint32) for x in pads]
        self.count = self.info["take"]  # controller 1 belongs to the player from this read on
        if data:  # the data device in port 2; faults: numbers of its reads that go wrong
            d.n64_device(data, C.c_uint32(len(data)), C.c_double(self.info["cell"]), (C.c_uint32 * max(1, len(faults)))(*faults), C.c_uint32(len(faults)))
        self.feed()
        self.vi, self.sound, self.pixels = 0, (C.c_int16 * 400000)(), (C.c_uint32 * (2560 * 2304))()

    def feed(self, live=()):
        """live: words of controller 1 from read number count on"""
        one = np.concatenate([self.pads[0][:self.count], np.array(live, np.uint32)]).astype(np.uint32)
        self.d.n64_movie(one.ctypes.data_as(C.POINTER(C.c_uint32)), C.c_uint32(len(one)))
        for i in (1, 2, 3):
            self.d.n64_movie_port(C.c_uint32(i + 1), self.pads[i].ctypes.data_as(C.POINTER(C.c_uint32)), C.c_uint32(len(self.pads[i])))

    def hold(self, word):
        """controller 1 stays like this from now on. While the worlds come in it is read many times per picture"""
        self.d.n64_pad(C.c_uint32(word))

    def frame(self):
        self.d.n64_frame()
        self.vi += 1

    @property
    def polls(self): return self.d.n64_polls()

    def fast(self, on=1): self.d.n64_recompiler(on, on)

    def u32(self, a): return self.d.n64_r32(C.c_uint32(a))
    def w32(self, a, v): self.d.n64_w32(C.c_uint32(a), C.c_uint32(v & 0xFFFFFFFF))
    def wf32(self, a, v): self.w32(a, struct.unpack(">I", struct.pack(">f", v))[0])
    def u16(self, a): return self.d.n64_r16(C.c_uint32(a))
    def s16(self, a): return (self.u16(a) ^ 0x8000) - 0x8000
    def u8(self, a): return self.d.n64_r8(C.c_uint32(a))
    def f32(self, a): return struct.unpack(">f", struct.pack(">I", self.u32(a)))[0]

    def read(self, a, n, rdram=False):
        b = (C.c_uint8 * (n + 3 & ~3))()
        (self.d.n64_read_rdram if rdram else self.d.n64_read)(C.c_uint32(a), b, C.c_uint32(len(b)))
        return bytes(b[:n])

    def finish_picture(self):
        """before save: the settings of the picture chip are not in a state, so one from the middle of a picture can stop the chip when it is loaded"""
        for _ in range(120):
            if not self.u32(DRAWING):
                break
            self.frame()

    def save(self, path):
        n = self.d.n64_save_state()
        b = (C.c_uint8 * n)()
        self.d.n64_state_copy(b)
        pathlib.Path(path).write_bytes(struct.pack("<I", self.vi) + bytes(b))

    def load(self, path):
        d = pathlib.Path(path).read_bytes()
        self.vi = struct.unpack("<I", d[:4])[0]
        assert not self.d.n64_load_state(d[4:], C.c_uint32(len(d) - 4)), "the state does not fit"

    def image(self):
        wh = self.d.n64_image(self.pixels, len(self.pixels))
        w, h = wh >> 16, wh & 0xFFFF
        a = np.ctypeslib.as_array(self.pixels)[:w * h].reshape(h, w)
        return np.stack([a >> 16 & 255, a >> 8 & 255, a & 255], 2).astype(np.uint8)

    def shot(self, path): png.write(path, self.image())

    def pcm(self):
        n = self.d.n64_sound(self.sound, len(self.sound))
        return np.ctypeslib.as_array(self.sound)[:2 * n].copy().reshape(-1, 2)
