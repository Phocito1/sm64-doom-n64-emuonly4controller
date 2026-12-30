"""Songs of the user's DOOM.WAD (lumps D_*, MUS format) -> looping sequences for Mario 64's sound program, played by our own bank of Mario 64's instruments.

    python tools/music.py [DOOM.WAD] [--rom SM64.z64] [--out folder]      sizes and checks of all songs, and the files with --out

    songs(wad path) -> {"E1M1": sequence, ..., "INTER", "INTRO", "INTROA", "VICTOR", "BUNNY"}      bank(rom path) -> the sound bank they all need
The song of the title and the first level is ours: ourtune.py.

A MUS file: "MUS\\x1a", length, place of the score, .. Then events: bit 7 = time follows, bits 4-6 kind, bits 0-3 channel (15 = drums). 140 ticks per second.
"""
import argparse
import bisect
import collections
import pathlib
import struct
import zlib

import midi
import midi2seq
from midi2seq import DRUM, INSTRUMENT, PPQ, Part
from music_player import Bank, check

RATE = 140
LOUDNESS = 1.0  # 1 = one voice at volume 100 all the time, about 2300 rms of 32767 (measured); songs of the game have 2200 to 5800
# General MIDI program -> (instrument, loudness, weight), those that this WAD uses. guitar: see arrange()
GUITAR, LOW = ("guitar", 90, 7), ("slap", 125, 9)
STRINGS, CHOIR, BELLS, HORN, LEAD = ("strings", 75, 5), ("choir", 70, 4), ("gamelan", 90, 6), ("horns", 80, 6), ("square", 75, 6)
KEYS, PIPE, BRASS, DRONE = ("harpsichord", 90, 6), ("flute", 80, 6), ("brass", 90, 6), ("strings", 45, 3)
PROGRAMS = {
    0: ("piano", 100, 6), 6: KEYS, 7: KEYS, 10: BELLS, 11: BELLS, 13: BELLS, 15: BELLS, 18: ("organ", 70, 4), 28: ("chug", 90, 8), 29: GUITAR, 30: GUITAR, 31: LEAD,
    32: ("bass", 125, 9), 33: LOW, 34: LOW, 37: LOW, 38: ("chug", 100, 9), 40: STRINGS, 41: STRINGS, 42: STRINGS, 43: STRINGS, 44: STRINGS, 45: ("pizzicato", 100, 6), 46: BELLS,
    47: ("timpani", 100, 8), 48: STRINGS, 49: STRINGS, 50: STRINGS, 51: STRINGS, 52: CHOIR, 55: ("hit", 90, 7), 62: BRASS, 63: BRASS, 70: HORN, 72: PIPE, 75: PIPE, 79: PIPE,
    80: LEAD, 81: ("organ", 90, 5), 82: ("organ", 80, 5), 87: ("saw", 90, 6), 92: CHOIR, 94: CHOIR, 97: DRONE, 101: DRONE, 102: ("synth", 80, 5), 108: BELLS,
    117: ("timpani", 100, 7), 118: ("timpani", 100, 8), 119: DRONE, 120: DRONE, 123: ("flute", 50, 3),
}
# the others by the groups of eight that General MIDI has
FAMILIES = [("piano", 100, 6), BELLS, ("organ", 70, 4), ("pizzicato", 100, 6), ("bass", 125, 9), STRINGS, CHOIR, BRASS, HORN, PIPE, LEAD, CHOIR, DRONE, KEYS, ("timpani", 100, 7), DRONE]
# General MIDI drum -> (drum, loudness), hats and cymbals may go first when there are too many notes
HITS = {35: ("boom", 1), 36: ("kick", 1), 38: ("snare", 1), 40: ("snare", 1), 41: ("tom1", 1), 43: ("tom2", 1), 45: ("tom3", 1), 47: ("tom4", 1),
        48: ("tom5", 1), 50: ("tom6", 1), 56: ("metal", .7), 63: ("conga", .9), 64: ("conga", .9), 75: ("clave", .7)}
CYMBALS = {42: ("closed", .7), 44: ("closed", .6), 46: ("open", .65), 49: ("crash", .8), 57: ("crash", .8), 55: ("crash", .7), 52: ("crash", .8), 51: ("ride", .6), 59: ("ride", .55), 53: ("bell", .6),
           80: ("bell", .5), 81: ("bell", .6)}


def lumps(path):
    """-> {name without D_: MUS data}"""
    d = pathlib.Path(path).read_bytes()
    n, at = struct.unpack("<2I", d[4:12])
    out = {}
    for p, size, name in struct.iter_unpack("<2I8s", d[at:at + 16 * n]):
        if name.startswith(b"D_") and d[p:p + 4] in (b"MUS\x1a", b"MThd"):
            out[name.rstrip(b"\0").decode()[2:]] = d[p:p + size]
    return out


def read_mus(d):
    """-> notes [(start, end, channel, program, key, velocity)], curves {(channel, "volume" / "pan" / "bend"): [(time, value)]}, length. Times in 1/140 s"""
    p, t = struct.unpack("<H", d[6:8])[0], 0
    notes, curves, on, program, loud = [], collections.defaultdict(list), {}, [0] * 16, [100] * 16

    def end(c, key):
        s, g, v = on.pop((c, key))
        if t > s:
            notes.append((s, t, c, g, key, v))

    while True:
        e = d[p]
        kind, c = e >> 4 & 7, e & 15
        if kind == 6:
            break
        a = d[p + 1]
        p += 2 if kind < 4 else 3 if kind == 4 else 1
        if kind in (0, 1) and (c, a & 127) in on:
            end(c, a & 127)
        if kind == 1:
            if a & 128:
                loud[c] = d[p]
                p += 1
            if loud[c]:
                on[c, a & 127] = t, program[c], min(127, loud[c])
        elif kind == 2:
            curves[c, "bend"].append((t, round((a - 128) / 64 / 12 * 127)))
        elif kind == 3 and a in (10, 11):  # silence on this channel
            for key in [k for x, k in on if x == c]:
                end(c, key)
        elif kind == 4:
            v = d[p - 1]
            if a == 0:
                program[c] = v
            elif a in (3, 4):
                curves[c, "volume" if a == 3 else "pan"].append((t, min(127, v)))
        if e & 128:
            n = 0
            while True:
                n = n << 7 | d[p] & 127
                p += 1
                if d[p - 1] < 128:
                    break
            t += n
    for c, key in list(on):
        end(c, key)
    return sorted(notes), curves, t


def tempo(notes, length):
    """The number of beats that fits: most notes have to begin on quarters of a beat. -> beats, whole beats per minute"""
    starts = sorted({n[0] for n in notes})
    best = None
    for beats in range(max(4, length * 60 // RATE // 60), length * 240 // RATE // 60 + 1):
        unit = length / beats / 4
        if not 100 <= RATE * 60 * beats / length < 205:
            continue
        miss = sum(min(2, abs(s / unit - round(s / unit)) * unit) for s in starts) / len(starts)
        best = min(best or (9, 0), (miss + (0 if beats % 4 == 0 else .1), beats))
    return best[1], round(RATE * 60 * best[1] / length)


def grid(scale):
    """-> function time -> tick, on the coarsest part of a beat that is less than 1.1 (for ends 2.1) MUS ticks away"""
    def snap(t, slack=1.1):
        x = t * scale
        for g in (12, 8, 6, 4, 3, 2):
            if abs(x - round(x / g) * g) <= slack * scale:
                return round(x / g) * g
        return round(x)
    return snap


def level(curve, t, default):
    i = bisect.bisect_right(curve, (t, 1 << 20)) - 1
    return curve[i][1] if i >= 0 else default


def follow(curve, notes, step, gap, default):
    """The curve while `notes` sound, without changes smaller than `step` or closer together than `gap` ticks"""
    out, end = [(0, level(curve, notes[0][0], default))], 0
    for s, e, *_ in notes:
        points = [(s, level(curve, s, default))] if s >= end else []
        points += curve[bisect.bisect_right(curve, (max(s, end), 1 << 20)):bisect.bisect_left(curve, (e, -999))]
        end = max(end, e)
        for i, (t, v) in enumerate(points):
            last = i + 1 == len(points) or points[i + 1][0] - t > gap  # it stays there for a while
            if v != out[-1][1] and (last or abs(v - out[-1][1]) >= step and t - out[-1][0] >= gap):
                if t > out[-1][0]:
                    out.append((t, v))
                else:
                    out[-1] = t, v
    return out


def merge(parts):
    """Puts parts with the same instrument into one channel if they lie close together, and also far apart if there are too many channels"""
    def channels(): return sum(-(-len(midi2seq.voices(p.notes)) // 4) for p in parts)

    for far in (30, 127):
        for p in sorted(parts, key=lambda p: p.weight):
            for q in parts:
                if q is p or q.instrument != p.instrument or p.instrument == "drums" or p.curves or q.curves or abs(p.pan - q.pan) > far or far == 127 and channels() <= midi2seq.CHANNELS:
                    continue
                notes = q.notes + [(*n[:3], min(127, round(n[3] * (p.volume / q.volume) ** .5))) for n in p.notes]
                if len(midi2seq.voices(notes)) <= 4:
                    q.notes, q.pan, q.weight = sorted(notes), (p.pan + q.pan) // 2, max(p.weight, q.weight)
                    parts.remove(p)
                    break
    while channels() > midi2seq.CHANNELS:  # still too many: without the part that matters least
        parts.remove(min(parts, key=lambda p: (p.weight, sum((n[1] - n[0]) * n[3] for n in p.notes) * p.volume)))
    return parts


def balance(parts, total):
    """Makes the songs about equally loud. The quiet ones get at most 3 times the volume"""
    power = 0
    for p in parts:
        ring = 12 if p.instrument in ("drums", "chug", "timpani") else total
        power += sum(min(e - s, ring) * (level(p.curves.get("volume", []), (s + e) // 2, p.volume) / 100 * (v / 127) ** 2) ** 2 for s, e, _, v in p.notes)
    more = min(3, LOUDNESS / (power / total) ** .5)
    for p in parts:
        top = max(n[3] for n in p.notes)  # the notes get the full range, the channel the rest
        p.notes = [(s, e, k, max(1, round(v * 127 / top))) for s, e, k, v in p.notes]
        f = more * (top / 127) ** 2
        p.volume = round(f * p.volume)
        if "volume" in p.curves:
            p.curves["volume"] = [(t, round(f * v)) for t, v in p.curves["volume"]]
    return parts


def arrange(mus, sounds):
    """-> parts, length in ticks, beats per minute, notes left out because they are doubled or silent"""
    if mus[:4] == b"MThd":
        notes, curves, length, beats, bpm = midi.read(mus)
    else:
        notes, curves, length = read_mus(mus)
        beats, bpm = tempo(notes, length)
    total = beats * PPQ
    snap = grid(total / length)
    lines = {}
    for s, e, c, g, key, v in notes:
        a = snap(s)
        if a < total:
            lines.setdefault((c, g), []).append((a, min(total, max(a + 3, snap(e, 2.1))), key, v))
    curves = {k: [(min(total - 1, round(t * total / length)), v) for t, v in x] for k, x in curves.items()}
    parts, silent = [], 0
    for (c, g), line in sorted(lines.items()):
        volume, pan, bend = (curves.get((c, k), []) for k in ("volume", "pan", "bend"))
        if c == 15:
            for table, weight in (HITS, 10), (CYMBALS, 4):
                hits = {(s, DRUM[table[k][0]]): min(127, round(v * table[k][1] * (level(volume, s, 100) / 100) ** .5)) for s, _, k, v in line if k in table}
                parts.append(Part("drums", [(s, s + 6, k, v) for (s, k), v in sorted(hits.items()) if v], 90, 64, 8, weight))
            continue
        name, loud, weight = PROGRAMS.get(g) or FAMILIES[g // 8]
        heard = sorted(n for n in line if max([level(volume, n[0], 100)] + [v for t, v in volume if n[0] < t < n[1]]) >= 12)
        silent += len(line) - len(heard)
        groups = {name: heard}
        if name == "guitar":  # short notes are muted strings, long ones ring, and solos above the reach of the sawtooth go to the square synth
            high = {n[0] // (4 * PPQ) for n in heard if n[2] - 21 > sounds.top(INSTRUMENT["saw"]) - 2}
            groups = {"chug": [], "saw": [], "square": []}
            for n in heard:
                groups["square" if n[0] // (4 * PPQ) in high else "chug" if (n[1] - n[0]) * 60 / PPQ / bpm < .19 else "saw"].append(n)
        for name, group in groups.items():
            if not group:
                continue
            top = sounds.top(INSTRUMENT[name]) - 2 * any(v for _, v in bend)
            for top in top, min(63, top):  # a track reaches over 64 semitones: only parts that are wider get the lower limit
                own = []
                for s, e, k, v in group:
                    k -= 21
                    k += -12 * -(-max(0, k - top) // 12) or 12 * -(min(0, k) // 12)
                    own.append((s, e, k, v))
                if max(n[2] for n in own) - min(n[2] for n in own) < 64:
                    break
            volumes = [(t, min(127, round(loud * (v / 100) ** 1.3))) for t, v in volume]
            moving = {"volume": follow(volumes, own, 8, 6, loud), "pan": follow(pan, own, 12, 12, 64), "bend": follow(bend, own, 2, 3, 0)}
            peak = max(v for _, v in moving["volume"])
            parts.append(Part(name, own, peak, moving["pan"][0][1], 12, weight + (name == "chug"),
                              {k: x for k, x in moving.items() if len(x) > 1 or k == "bend" and x[0][1]}))
    last = max(n[1] for p in parts for n in p.notes)
    while last <= total - 4 * PPQ:  # silent bars before the song starts again
        total -= 4 * PPQ
    # the same notes on the same instrument twice only cost voices
    doubled, seen = 0, {}
    for p in parts:
        if p.instrument == "drums":
            continue
        own = {(n[0], n[2]) for n in p.notes}
        for q in seen.setdefault(p.instrument, []):
            both = own & {(n[0], n[2]) for n in q.notes}
            if len(both) > .7 * len(own):
                q.pan = (p.pan + q.pan) // 2
            p.notes = [n for n in p.notes if (n[0], n[2]) not in both]
            own -= both
            doubled += len(both)
        seen[p.instrument].append(p)
    return balance(merge([p for p in parts if p.notes]), total), total, bpm, doubled + silent


def convert(mus, sounds):
    """-> sequence, length in ticks, notes in the song, notes left out: doubled or silent, too many at once"""
    parts, total, bpm, doubled = arrange(mus, sounds)
    n = sum(len(p.notes) for p in parts)
    over = midi2seq.limit(parts)
    return midi2seq.write(parts, total, bpm), total, n + doubled, doubled, over


def songs(wad, rom):
    sounds = Bank(bank(rom))
    return {name: convert(mus, sounds)[0] for name, mus in lumps(wad).items()}


def bank(rom, recipe=False):
    return midi2seq.bank(pathlib.Path(rom).read_bytes(), recipe)


def report(name, data, sounds, length=None, text=""):
    info, notes, wrong = check(data, sounds, length)
    print(f"{name:8}{len(data):6} bytes, zlib {len(zlib.compress(data, 9)):5}, {info['seconds']:6.1f} s, {info['tempo']:3} bpm, {len(notes):4} notes in {info['channels']:2} channels, "
          f"held {info['held']:2}, ringing {info['ringing']:2}, silence {info['longest silence']:4.2f} s, at the seam {info['silence at the seam']:4.2f} s{text}{'  WRONG: ' + ', '.join(wrong) if wrong else ''}")
    return not wrong


def main():
    import config
    import ourtune
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("wad", nargs="?", default=str(config.get("wad"))), a.add_argument("--rom", default=str(config.get("rom"))), a.add_argument("--out")
    a = a.parse_args()
    b = bank(a.rom)
    sounds, files, good, seen = Bank(b), {"bank": b, "ours": ourtune.song()}, True, {}
    print(f"bank    {len(b):6} bytes, zlib {len(zlib.compress(b, 9))}")
    good &= report("ours", files["ours"], sounds, ourtune.LENGTH)
    for name, mus in lumps(a.wad).items():
        data, total, n, doubled, over = convert(mus, sounds)
        files[name] = data
        if data in seen:
            print(f"{name:8}= {seen[data]}")
            continue
        seen[data] = name
        good &= report(name, data, sounds, total, f". MUS {len(mus)}, {n} notes, left out: doubled or silent {doubled}, too many {over}")
    print(f"{len(seen)} different songs of the WAD, {sum(map(len, seen))} bytes, zlib one by one {sum(len(zlib.compress(x, 9)) for x in seen)}")
    if a.out:
        for name, data in files.items():
            (pathlib.Path(a.out) / f"{name}.bin").write_bytes(data)
    raise SystemExit(not good)


if __name__ == "__main__":
    main()
