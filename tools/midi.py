"""Reads a MIDI file for tools/music.py, with the same result as its read_mus(), but times are in ticks of 1/48 beat and the tempo is known."""
import collections
import struct

PPQ = 48


def events(d):
    """-> [(tick, status, a, b)] of all tracks in order, ticks per beat, {tick: microseconds per beat}"""
    size, _, tracks, division = struct.unpack(">IHHH", d[4:14])
    assert division < 0x8000, "a MIDI file that counts in pictures"
    p, out, speed = 8 + size, [], {}
    for track in range(tracks):
        n = struct.unpack(">I", d[p + 4:p + 8])[0]
        q, end, t, status = p + 8, p + 8 + n, 0, 0
        p = end

        def number():
            nonlocal q
            v = 0
            while True:
                v, q = v << 7 | d[q] & 127, q + 1
                if d[q - 1] < 128:
                    return v
        while q < end:
            t += number()
            if d[q] >= 128:
                status, q = d[q], q + 1
            if status == 0xFF:
                kind, q = d[q], q + 1
                n = number()
                if kind == 0x51:
                    speed[t] = int.from_bytes(d[q:q + 3], "big")
                q += n
                if kind == 0x2F:
                    out.append((t, 9999, track, 0xFF, 0, 0))
                    break
            elif status in (0xF0, 0xF7):
                n = number()
                q += n
            else:
                two = status >> 4 not in (0xC, 0xD)
                out.append((t, len(out), track, status, d[q], d[q + 1] if two else 0))
                q += 1 + two
    out.sort(key=lambda e: e[0])  # stays in the order of the tracks
    return [(t, s, a, b) for t, _, _, s, a, b in out], division, speed


def read(d):
    """-> notes [(start, end, channel, program, key, velocity)], curves {(channel, "volume" / "pan" / "bend"): [(time, value)]}, length, beats, beats per minute. Channel 15 = drums"""
    ev, division, speed = events(d)
    end = ev[-1][0]
    marks = sorted({0: 500000, **speed}.items())
    lasts = collections.Counter()
    for (t, v), (u, _) in zip(marks, marks[1:] + [(end, 0)]):
        lasts[v] += max(0, u - t) * v
    main = lasts.most_common(1)[0][0]
    bpm = 60e6 / main
    while bpm < 90:
        bpm *= 2
    while bpm >= 205:
        bpm /= 2
    per = main * bpm / 60e6  # beats of ours per beat of the file
    begin, now = [], 0.0  # a song has one tempo with us: other parts get longer or shorter notes
    for (t, v), (u, _) in zip(marks, marks[1:] + [(end, 0)]):
        begin.append((t, now, v / main))
        now += (u - t) * v / main

    def when(t):
        a, b, f = next(x for x in reversed(begin) if x[0] <= t)
        return round((b + (t - a) * f) / division * per * PPQ)

    notes, curves, on = [], collections.defaultdict(list), {}
    program, volume, expression, bends, held, pedal = [0] * 16, [100] * 16, [127] * 16, [2] * 16, [set() for _ in range(16)], [False] * 16

    def off(c, key, t):
        s, g, v = on.pop((c, key))
        if t > s:
            notes.append((s, t, c, g, key, v))

    for tick, s, a, b in ev:
        if s == 0xFF:
            continue
        t, kind, c = when(tick), s >> 4, s & 15
        c = 15 if c == 9 else 9 if c == 15 else c
        if kind == 9 and b:
            if (c, a) in on:
                off(c, a, t)
            held[c].discard(a)
            on[c, a] = t, program[c], b
        elif kind in (8, 9):
            if (c, a) in on:
                if pedal[c]:
                    held[c].add(a)
                else:
                    off(c, a, t)
        elif kind == 0xC:
            program[c] = a
        elif kind == 0xE:
            curves[c, "bend"].append((t, max(-127, min(127, round(((b << 7 | a) - 8192) / 8192 * bends[c] / 12 * 127)))))
        elif kind == 0xB:
            if a in (7, 11):
                (volume if a == 7 else expression)[c] = b
                curves[c, "volume"].append((t, round(volume[c] * expression[c] / 127)))
            elif a == 10:
                curves[c, "pan"].append((t, b))
            elif a == 6:
                bends[c] = b if 0 < b <= 24 else bends[c]
            elif a == 64:
                pedal[c] = b >= 64
                if b < 64:
                    for key in held[c]:
                        if (c, key) in on:
                            off(c, key, t)
                    held[c].clear()
            elif a in (120, 123):
                for key in [k for x, k in on if x == c]:
                    off(c, key, t)
    last = when(end)
    for c, key in list(on):
        off(c, key, last)
    last = max(last, max(n[1] for n in notes))
    beats = -(-last // PPQ)
    return sorted(notes), curves, beats * PPQ, beats, round(bpm)
