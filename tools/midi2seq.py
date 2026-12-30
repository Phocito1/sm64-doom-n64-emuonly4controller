"""Our own sound bank and the writer of looping sequences, for the sound program of Super Mario 64 (US).

Adapted from src/midi2seq.py of sm64-videocompiler: the MIDI part is gone, new are loops, curves of volume, pan and pitch, a note limit and our own bank.
Commands: include/seq_macros.inc and src/audio/seqplayer.c of the decompilation. Banks: src/audio/internal.h (AudioBank).

The bank holds only instruments of the game. It is put together from the tables in the user's ROM, the samples stay in the cartridge.
"""
import collections
import dataclasses
import struct

PPQ = 48        # ticks per beat
HELD = 9        # notes of a song that may be held at the same time. The game sounds 16, the rest is for sound effects and for notes that fade out
CHANNELS = 12   # of the 32 that all three sequence players share
SONG, BANK = 0x19, 0x1D  # number of the game song and of the sound bank we take the place of: last Bowser fight, not used by our game
GAIN = 0.8      # of all channels
VOLUME = 85     # what the game itself goes back to after a jingle: sBackgroundMusicDefaultVolume[SONG]
CTL, TBL = 0x57B720, 0x593560  # gSoundDataADSR, gSoundDataRaw in the US ROM
SAMPLES = 0x11  # the C code adds the place of the samples of this bank of the game: gAlTbl->seqArray[0x11].offset

# envelopes: (time in 1/240 s, level), 0 = end, -1 = hold
HOLD = [(2, 32700), (-1, 0)]
CHUG = [(2, 32700), (14, 25000), (50, 11000), (130, 0), (0, 0)]
PLUCK = [(2, 32700), (60, 20000), (400, 0), (0, 0)]
# name: bank and instrument of the game, volume that makes it as loud as the others (measured), then changes: release (bigger = shorter: 5.7 s / value), envelope, semitones
INSTRUMENTS = {
    "saw": (0x18, 1, 36, 100), "chug": (0x18, 1, 100, 100, CHUG), "square": (0x18, 2, 42, 90), "slap": (0x11, 6, 60, 120), "bass": (0x11, 1, 48, 120),
    "organ": (0x18, 0, 52, 120), "pipes": (0x1D, 0, 103, 24), "strings": (0x12, 6, 65, 24), "monks": (0x10, 0, 69, 20), "choir": (0x19, 0, 55, 20), "brass": (0x19, 1, 121, 90),
    "horns": (0x25, 5, 50, 60), "hit": (0x12, 3, 80, 120), "timpani": (0x19, 12, 127, 14), "piano": (0x25, 4, 76, 40), "gamelan": (0x10, 2, 127, 24, PLUCK, -18.2),
    "pizzicato": (0x0E, 3, 127, 43), "flute": (0x25, 6, 62, 50, None, -12), "harpsichord": (0x1E, 1, 127, 60), "synth": (0x11, 7, 118, 100),
}
# name: (bank, instrument or D for its drums, pitch), pan (0 left, 64 middle, 127 right), release
D = 0x7F
DRUMS = {
    "kick": (0x11, D, 14, 64, 20), "boom": (0x12, 8, 14, 64, 20), "snare": (0x11, 12, 19, 66, 14),
    "closed": (0x11, 10, 19, 44, 20), "open": (0x11, 10, 25, 44, 14), "crash": (0x11, 11, 28, 84, 10), "bell": (0x11, 11, 32, 78, 14), "ride": (0x11, 11, 40, 78, 20),
    "tom1": (0x11, D, 20, 30, 12), "tom2": (0x11, D, 22, 40, 12), "tom3": (0x11, D, 24, 50, 12), "tom4": (0x11, D, 26, 60, 12), "tom5": (0x11, D, 28, 76, 12), "tom6": (0x11, D, 30, 88, 12),
    "conga": (0x11, D, 55, 84, 14), "clave": (0x11, D, 63, 90, 14), "metal": (0x12, 8, 10, 74, 12), "deep": (0x10, 4, 27, 64, 6), "timpani": (0x19, 12, 17, 44, 10),
}
INSTRUMENT, DRUM = ({name: i for i, name in enumerate(x)} for x in (INSTRUMENTS, DRUMS))


def bank(rom, recipe=False):
    """The user's ROM -> our bank. recipe: without what is copied from the cartridge, a list for src/song.c follows instead (place in the cartridge, place in the bank, bytes), and head[3] says where. Bank: number of instruments, number of drums, 8 free bytes, then the data like the game has it (places relative to the byte after the header)"""
    def table(at):
        return [struct.unpack_from(">II", rom, at + 4 + 8 * i) for i in range(struct.unpack_from(">H", rom, at + 2)[0])]

    ctl, tbl = table(CTL), table(TBL)
    out, seen, copies = bytearray(4 + 4 * len(INSTRUMENTS) + 4 * len(DRUMS)), {}, []

    def put(data):
        if data not in seen:
            out.extend(bytes(-len(out) % 16))
            seen[data] = len(out)
            out.extend(data)
        return seen[data]

    def copy(at, size):
        data = rom[at:at + size]
        if data not in seen:
            copies.append((at, put(data), size))
        return seen[data]

    def base(b): return CTL + ctl[b][0] + 16
    def word(b, at): return struct.unpack_from(">I", rom, base(b) + at)[0]

    def sound(b, at, tune=0):
        """(place of a sample, tuning) in bank b of the game -> the same in ours"""
        place, tuning = struct.unpack_from(">If", rom, base(b) + at)
        if not place:
            return 0, 0.0
        _, address, loop, book, size = struct.unpack_from(">5I", rom, base(b) + place)
        order, predictors = struct.unpack_from(">2I", rom, base(b) + book)
        repeat = copy(base(b) + loop, 48 if word(b, loop + 8) else 16)
        coefficients = copy(base(b) + book, 8 + 16 * order * predictors)
        return put(struct.pack(">5I", 0, address + tbl[b][0] - tbl[SAMPLES][0], repeat, coefficients, size)), tuning * 2 ** (tune / 12)

    def envelope(b, at, own=None):
        if own:
            return put(b"".join(struct.pack(">2h", *x) for x in own))
        n = 4
        while struct.unpack_from(">h", rom, base(b) + at + n - 4)[0] > 0:
            n += 4
        return copy(base(b) + at, n)

    for i, (b, k, _, release, *own) in enumerate(INSTRUMENTS.values()):
        at = word(b, 4 + 4 * k)
        _, low, high, _, env = struct.unpack_from(">4BI", rom, base(b) + at)
        shape, tune = own + [None, 0][len(own):]
        head = struct.pack(">4BI", 0, low, high, release, envelope(b, env, shape))
        struct.pack_into(">I", out, 4 + 4 * i, put(head + b"".join(struct.pack(">If", *sound(b, at + x, tune)) for x in (8, 16, 24))))
    drums = 4 + 4 * len(INSTRUMENTS)
    struct.pack_into(">I", out, 0, drums)
    for i, (b, k, pitch, pan, release) in enumerate(DRUMS.values()):
        if k == D:
            at = word(b, word(b, 0) + 4 * pitch)
            sample, tuning = sound(b, at + 4)
        else:
            at = word(b, 4 + 4 * k)
            low, high = rom[base(b) + at + 1:][:2]
            sample, tuning = sound(b, at + (8 if pitch < low else 16 if pitch <= high else 24))
            tuning *= 2 ** ((pitch - 39) / 12)
        struct.pack_into(">I", out, drums + 4 * i, put(struct.pack(">4BIfI", release, pan, 0, 0, sample, tuning, envelope(b, 0, HOLD))))
    out.extend(bytes(-len(out) % 16))
    if not recipe:
        return struct.pack(">4I", len(INSTRUMENTS), len(DRUMS), 0, 0) + out
    for _, to, size in copies:
        out[to:to + size] = bytes(size)
    return struct.pack(">4I", len(INSTRUMENTS), len(DRUMS), 0, 16 + len(out)) + out + b"".join(struct.pack(">I2H", at, 16 + to, size) for at, to, size in copies) + bytes(16)


@dataclasses.dataclass
class Part:
    instrument: str  # a name of INSTRUMENTS, or "drums"
    notes: list      # [(start, end, pitch, velocity)] in ticks. Pitch 39 = middle C (MIDI key - 21), for the drums a number of DRUM
    volume: int = 100  # 100 = as loud as a voice that leads
    pan: int = 64
    reverb: int = 10
    weight: int = 3  # which notes go first when there are too many: 2 (least) to 13. Sound effects of the game have 14
    curves: dict = dataclasses.field(default_factory=dict)  # {"volume" or "pan" or "bend": [(tick, value)]}, a bend of 127 is an octave


CURVES = {"volume": 0xDF, "pan": 0xDD, "bend": 0xD3}


def limit(parts, held=HELD):
    """Leaves out the least important notes wherever more than `held` would be held at once. -> number of notes left out"""
    every = sorted((n[0], -p.weight, -n[3], i, n) for i, p in enumerate(parts) for n in p.notes)
    now, gone = [], collections.defaultdict(set)
    for start, *_, i, n in every:
        now = [x for x in now if x[2][1] > start] + [(parts[i].weight, i, n)]
        if len(now) > held:
            # the least weight goes, then the oldest and the quietest
            worst = min(now, key=lambda x: (x[0], x[2][0], x[2][3]))
            now.remove(worst)
            gone[worst[1]].add(worst[2])
    for i, notes in gone.items():
        parts[i].notes = [n for n in parts[i].notes if n not in notes]
    return sum(map(len, gone.values()))


def var(n):
    return bytes([n]) if n < 0x80 else bytes([0x80 | n >> 8, n & 0xFF])


def delay(op, n):
    out = b""
    while n > 0:
        k = min(n, 0x7F00)
        out += bytes([op]) + var(k)
        n -= k
    return out


def voices(notes):
    """Gives every note to the first voice that is free"""
    out = []
    for n in sorted(notes):
        for q in out:
            if q[-1][1] <= n[0]:
                q.append(n)
                break
        else:
            out.append([n])
    return out


def layer(notes, length):
    """One voice -> list of commands, together exactly `length` ticks"""
    out, last = [], None
    if notes[0][0]:
        out.append(delay(0xC0, notes[0][0]))
    for (start, end, pitch, v), after in zip(notes, [n[0] for n in notes[1:]] + [length]):
        step, rest = after - start, after - end
        silent = -(-rest * 256 // step)
        if silent > 255 or step > 0x7F00:
            out.append(bytes([0x40 + pitch]) + var(end - start) + bytes([v]) + delay(0xC0, rest))
            last = end - start
        else:
            if step == last:
                out.append(bytes([0x80 + pitch, v, silent]))
            elif silent:
                out.append(bytes([pitch]) + var(step) + bytes([v, silent]))
            else:
                out.append(bytes([0x40 + pitch]) + var(step) + bytes([v]))
            last = step
    return out


def write(parts, length, bpm):
    """-> the sequence. It plays `length` ticks again and again: every voice jumps back to its own start"""
    out, fix, place = bytearray(), [], {}

    def ref(target):
        fix.append((len(out), target))
        out.extend(b"\0\0")

    def jump(target):
        out.append(0xFB)
        ref(target)

    channels = []
    for p in sorted((p for p in parts if p.notes), key=lambda p: -p.weight):
        v = voices(p.notes)
        channels += [(p, v[i:i + 4]) for i in range(0, len(v), 4)]
    assert len(channels) <= CHANNELS, f"{len(channels)} channels"
    out += bytes([0xD3, 0x20, 0xD7]) + struct.pack(">H", (1 << len(channels)) - 1) + bytes([0xDB, VOLUME, 0xDD, bpm])  # only quieter while the game is paused, channels, volume, tempo
    for i in range(len(channels)):
        out.append(0x90 + i)
        ref(("c", i))
    place["wait"] = len(out)
    out += delay(0xFD, 0x7F00)
    jump("wait")
    for i, (p, vs) in enumerate(channels):
        drums = p.instrument == "drums"
        pitches = [n[2] for v in vs for n in v]
        shift = min(0, min(pitches)) or max(0, max(pitches) - 63)
        assert max(pitches) - shift < 64, f"{p.instrument}: more than 64 semitones"
        place["c", i] = len(out)
        loud = GAIN * (127 if drums else INSTRUMENTS[p.instrument][2]) / 100
        out += bytes([0xC4, 0xC1, D if drums else INSTRUMENT[p.instrument], 0xDF, min(127, round(loud * p.volume)), 0xDD, p.pan, 0xDC, 0 if drums else 0x7F, 0xD4, p.reverb, 0xDB, shift & 255, 0x60 + p.weight])
        for j in range(len(vs)):
            out.append(0x90 + j)
            ref(("l", i, j))
        moves = sorted((t, CURVES[k], min(127, round(loud * v)) if k == "volume" else v & 255) for k, c in p.curves.items() for t, v in c)
        if moves:
            place["r", i], now = len(out), 0
            for t, op, v in moves:
                out += delay(0xFD, t - now) + bytes([op, v])
                now = t
            out += delay(0xFD, length - now)
            jump(("r", i))
        else:
            out.append(0xF3)
        for j, v in enumerate(vs):
            place["l", i, j] = len(out)
            out += b"".join(layer([(s, e, k - shift, x) for s, e, k, x in v], length))
            jump(("l", i, j))
    assert len(out) < 0x10000, f"{len(out)} bytes"
    for at, target in fix:
        out[at:at + 2] = struct.pack(">H", place[target])
    return bytes(out)
