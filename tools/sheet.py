"""Puts pictures of the emulator side by side: python tools/sheet.py out.png columns a.png b.png ..."""
import sys

import numpy as np

import png


def fit(a):
    h, w = a.shape[:2]
    if w >= 2 * h:  # twice as wide as it should be
        a = ((a[:, 0::2].astype(np.uint16) + a[:, 1::2]) // 2).astype(np.uint8)
    return a


def sheet(out, columns, files):
    a = [fit(png.read(f)) for f in files]
    a += [np.zeros_like(a[0])] * (-len(a) % columns)
    png.write(out, np.vstack([np.hstack(a[i:i + columns]) for i in range(0, len(a), columns)]))


if __name__ == "__main__":
    sheet(sys.argv[1], int(sys.argv[2]), sys.argv[3:])