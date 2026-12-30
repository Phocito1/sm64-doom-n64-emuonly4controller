"""Plays a sequence like the music program of the US game, without sound: which note starts when, and whether it repeats without a gap.

Adapted from src/music_player.py of sm64-videocompiler. Written after src/audio/seqplayer.c, src/audio/copt/seq_channel_layer_process_script_copt.inc.c and playback.c of
the decompilation. Knows the commands that midi2seq.py writes and reports all others. It never looks at how midi2seq.py made them."""
import collections
import struct

VOICES = 52     # SEQUENCE_LAYERS
UPDATES = 240   # per second, the unit of envelopes and releases
Note = collections.namedtuple("Note", "tick instrument pitch held velocity channel voice volume bend weight rings")  # held: ticks until release, rings: ticks until silence


class Bank:
    """Our bank as the game sees it after loading"""
    def __init__(self, data):
        self.n, self.drums = struct.unpack_from(">2I", data)
        self.d = data[16:]

    def at(self, kind, place):
        return struct.unpack_from(">" + kind, self.d, place)

    def sound(self, instrument, pitch):
        """-> (speed of the sample, its seconds or None if it repeats, release rate), None if there is no such sound"""
        if instrument == 0x7F:
            if pitch >= self.drums:
                return None
            at, = self.at("I", self.at("I", 0)[0] + 4 * pitch)
            release, _, _, _, sample, speed, env = self.at("4BIfI", at)
        else:
            if instrument >= self.n or not 0 <= pitch < 128:
                return None
            at, = self.at("I", 4 + 4 * instrument)
            _, low, high, release, env = self.at("4BI", at)
            sample, speed = self.at("If", at + (8 if pitch < low else 16 if pitch <= high else 24))
            speed *= 2 ** ((pitch - 39) / 12)
        if not sample:
            return None
        _, _, loop, _, size = self.at("5I", sample)
        repeats = self.at("4I", loop)[2]
        seconds = None if repeats else size // 9 * 16 / 32000 / speed
        fade, at = 0, env  # an envelope that falls to nothing ends the note too
        while self.at("h", at)[0] > 0:
            fade, at = fade + self.at("h", at)[0] / UPDATES, at + 4
        if self.at("h", at)[0] == 0:
            seconds = min(fade, seconds or fade)
        return speed, seconds, release

    def top(self, instrument):
        """The highest pitch that is not too fast for the resampler (4 times)"""
        return max(k for k in range(128) if self.sound(instrument, k)[0] < 3.9999)


def play(data, passes=3, sounds=None):
    """-> notes, info. Stops when everything stands where it stood `passes` times before. info: start and length of the repeated part in ticks (0 = it ends by itself),
    problems as text"""
    notes, problems = [], collections.Counter()
    channels, pc, wait, tick, tempo, seen = {}, 0, 0, 0, 120, {}
    info = {"loop": 0, "start": 0, "volume": 0, "held": 0, "ringing": 0, "longest silence": 0, "silence at the seam": 0}

    def byte(p):
        if p >= len(data):
            problems["reads past the end"] += 1
            return 0xFF
        return data[p]

    def word(p): return byte(p) << 8 | byte(p + 1)

    def number(p):  # one byte, or two with the top bit set
        return ((byte(p) & 0x7F) << 8 | byte(p + 1), p + 2) if byte(p) & 0x80 else (byte(p), p + 1)

    for _ in range(1 << 20):
        if wait:
            wait -= 1
        while not wait:
            c, pc = byte(pc), pc + 1
            if c == 0xFF:
                problems["the sequence ends"] += 1
                break
            if c == 0xFD:
                wait, pc = number(pc)
            elif c == 0xFB:
                pc = word(pc)
            elif c in (0xDD, 0xDB, 0xD3):  # tempo, volume, mute behaviour
                if c == 0xDD:
                    tempo = byte(pc)
                elif c == 0xDB:
                    info["volume"] = byte(pc)
                pc += 1
            elif c == 0xD7:
                channels = {i: None for i in range(16) if word(pc) >> i & 1}
                pc += 2
            elif c & 0xF0 == 0x90 and c & 15 in channels:
                channels[c & 15] = {"pc": word(pc), "wait": 0, "hang": False, "ins": None, "shift": 0, "bend": 0, "volume": 127, "weight": 3, "large": False, "voices": [None] * 4}
                pc += 2
            else:
                problems[f"unknown sequence command {c:02X}"] += 1
        if problems:
            break
        for i, x in channels.items():
            if x["wait"]:
                x["wait"] -= 1
            while not x["wait"] and not x["hang"]:
                p = x["pc"]
                c, a = byte(p), byte(p + 1)
                x["pc"] = p + 2
                if c == 0xFD:
                    x["wait"], x["pc"] = number(p + 1)
                elif c == 0xF3:
                    x["hang"] = True
                elif c == 0xFB:
                    x["pc"] = word(p + 1)
                elif c == 0xC4:
                    x["large"], x["pc"] = True, p + 1
                elif c & 0xF0 == 0x60:
                    x["weight"], x["pc"] = c & 15, p + 1
                elif c == 0xC1:
                    x["ins"] = a
                elif c == 0xDF:
                    x["volume"] = a
                elif c == 0xD3:
                    x["bend"] = (a ^ 128) - 128
                elif c == 0xDB:
                    x["shift"] = (a ^ 128) - 128
                elif c in (0xDD, 0xDC, 0xD4):  # pan, pan weight, reverb
                    pass
                elif c & 0xFC == 0x90:
                    x["voices"][c & 3], x["pc"] = {"pc": word(p + 1), "wait": 0, "step": 0}, p + 3
                else:
                    problems[f"unknown channel command {c:02X}"] += 1
                    break
            for j, v in enumerate(x["voices"]):
                if v is None:
                    continue
                if v["wait"] > 1:
                    v["wait"] -= 1
                    continue
                p, c = v["pc"], byte(v["pc"])
                while c == 0xFB:
                    p = word(p + 1)
                    c = byte(p)
                if c == 0xC0:
                    v["wait"], v["pc"] = number(p + 1)
                elif c > 0xC0 or not x["large"]:
                    problems[f"unknown voice command {c:02X}"] += 1
                else:
                    if c < 0x80:
                        v["step"], p = number(p + 1)
                        p -= 1
                    velocity, silent = byte(p + 1), 0 if c & 0xC0 == 0x40 else byte(p + 2)
                    v["wait"], v["pc"] = v["step"], p + 2 + (c & 0xC0 != 0x40)
                    held, pitch = v["step"] - (silent * v["step"] >> 8), (c & 63) + x["shift"]
                    rings = held
                    if sounds:
                        found = sounds.sound(x["ins"], pitch)
                        if not found:
                            problems[f"no sound {x['ins']} {pitch}"] += 1
                        else:
                            speed, seconds, release = found
                            if speed * 2 ** (max(0, x["bend"]) / 127) > 3.9999:
                                problems[f"too high for the resampler: {x['ins']} {pitch}"] += 1
                            per = tempo * 48 / 60  # ticks per second
                            rings = held + (32700 - 100) / (release * 24) / UPDATES * per
                            if seconds:
                                rings = min(rings, seconds * per)
                    notes.append(Note(tick, x["ins"], pitch, held, velocity, i, j, x["volume"], x["bend"], x["weight"], rings))
                if not v["wait"]:
                    problems["a step without time"] += 1
        state = (tuple(x[k] for x in channels.values() for k in ("wait", "pc", "bend", "volume", "hang")), tuple(v and (v["pc"], v["wait"]) for x in channels.values() for v in x["voices"]))
        seen.setdefault(state, []).append(tick)
        if len(seen[state]) > passes or problems:
            break
        tick += 1
    if not problems:
        info["start"], info["loop"] = seen[state][0], seen[state][1] - seen[state][0]
    if sum(v is not None for x in channels.values() if x for v in x["voices"]) > VOICES:
        problems["too many voices"] += 1
    for name, length in ("held", 3), ("ringing", 10):
        now = most = 0
        for _, d in sorted([(n[0], 1) for n in notes] + [(n[0] + n[length], -1) for n in notes]):
            now += d
            most = max(most, now)
        info[name] = most
    return notes, {**info, "tempo": tempo, "seconds": info["loop"] / 48 * 60 / tempo, "channels": len(channels), "problems": dict(problems)}


def check(data, sounds, length=None):
    """Plays the song several times over. -> (info, notes of one pass, list of mistakes)"""
    notes, info = play(data, 3, sounds)
    wrong = [f"{k} ({n}x)" for k, n in info["problems"].items()]
    size, start = info["loop"], info["start"]
    if size:
        passes = [sorted((n.tick - k * size, *n[1:]) for n in notes if k * size <= n.tick < (k + 1) * size) for k in range(3)]
        if start > 1:
            wrong.append(f"the repeated part starts only at tick {start}")
        if not passes[0] == passes[1] == passes[2]:
            wrong.append("the passes differ")
        if length and size != length:
            wrong.append(f"{size} ticks long instead of {length}")
        ends = {}
        for n in notes:  # a voice has to let go of a note before it plays the next one, also over the seam
            key = n.channel, n.voice
            if ends.get(key, 0) > n.tick:
                wrong.append(f"a note hangs over the next one at tick {n.tick}")
            ends[key] = n.tick + n.held
        if info["held"] > 16:
            wrong.append(f"{info['held']} notes at once")
        notes = [n for n in notes if n.tick < size]
        spans, silence = sorted((n.tick, n.tick + n.held) for n in notes), {}
        end = spans[0][0]
        for a, b in spans + [(spans[0][0] + size, 0)]:
            if a > end:
                silence[end] = a - end
            end = max(end, b)
        info["longest silence"] = max(silence.values(), default=0) / size * info["seconds"]
        info["silence at the seam"] = max(0, spans[0][0] + size - max(b for _, b in spans)) / size * info["seconds"]
    return info, notes, wrong
