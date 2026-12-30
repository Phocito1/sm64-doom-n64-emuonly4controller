"""Reads and writes PNG pictures with numpy and the standard library only."""
import pathlib
import struct
import zlib

import numpy as np


def read(path):
    """-> array (height, width, 4), uint8 RGBA"""
    d = pathlib.Path(path).read_bytes()
    assert d[:8] == b"\x89PNG\r\n\x1a\n", path
    at, idat, palette, clear = 8, b"", None, b""
    while at < len(d):
        n, kind = struct.unpack(">I4s", d[at:at + 8])
        body = d[at + 8:at + 8 + n]
        if kind == b"IHDR":
            w, h, depth, color, _, _, lace = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            palette = np.frombuffer(body, np.uint8).reshape(-1, 3)
        elif kind == b"tRNS":
            clear = body
        elif kind == b"IDAT":
            idat += body
        at += 12 + n
    assert not lace, "interlaced"
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color]
    row, step = (w * channels * depth + 7) // 8, max(1, channels * depth // 8)
    raw, out, last = zlib.decompress(idat), np.zeros((h, row), np.uint8), bytearray(row)
    for y in range(h):
        f, line = raw[y * (row + 1)], bytearray(raw[y * (row + 1) + 1:(y + 1) * (row + 1)])
        for i in range(row) if f else ():
            a, b, c = line[i - step] if i >= step else 0, last[i], last[i - step] if i >= step else 0
            if f == 4:
                p = a + b - c
                e = abs(p - a), abs(p - b), abs(p - c)
                a = a if e[0] <= e[1] and e[0] <= e[2] else b if e[1] <= e[2] else c
            line[i] = line[i] + (a if f in (1, 4) else b if f == 2 else (a + b) // 2) & 255
        out[y], last = np.frombuffer(bytes(line), np.uint8), line
    if depth < 8:
        out = np.unpackbits(out, axis=1).reshape(h, -1, depth) @ (1 << np.arange(depth)[::-1])
        out = out[:, :w * channels].astype(np.uint8) * (1 if color == 3 else 255 // ((1 << depth) - 1))
    elif depth == 16:
        out = out[:, ::2]
    out = out.reshape(h, w, channels)
    rgba = np.full((h, w, 4), 255, np.uint8)
    if color == 3:
        rgba[..., :3] = palette[out[..., 0]]
        table = np.full(256, 255, np.uint8)
        table[:len(clear)] = np.frombuffer(clear, np.uint8)
        rgba[..., 3] = table[out[..., 0]]
    elif color in (0, 4):
        rgba[..., :3] = out[..., :1]
        if color == 4:
            rgba[..., 3] = out[..., 1]
    else:
        rgba[..., :channels] = out
    return rgba


def write(path, a):
    """a: (height, width, 3 or 4) or (height, width), uint8"""
    a = np.asarray(a, np.uint8)
    a = np.repeat(a[..., None], 3, 2) if a.ndim == 2 else a
    h, w, c = a.shape
    raw = b"".join(b"\0" + a[y].tobytes() for y in range(h))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    pathlib.Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6 if c == 4 else 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
