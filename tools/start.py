"""The fixed start of the input (power-on, glitch, castle door, stage 1) and everything that travels after it. The start and the loader come from sm64-loader2 and sm64-loader3. Pure Python: the players' PCs run this too.

How the start works, after the glitch has made the first entry of a jump table for camera scenes point at the controller buffer:
the CPU runs that buffer once per game frame while the castle door scene plays, with $at = 0x80330024 and $t9 = 0x8033AFF4. What one frame runs:
  pad 1 (buttons, stick)  |  0, buttons of pad 2  |  stick of pad 2, 0  |  pad 3  |  0, buttons of pad 4   (the stick of pad 4 is not run, it carries data)
  once:   pad 1  addiu $gp,$t9,0x18          $gp = 0x8033B00C, the stick of pad 4; the game never changes $gp
  then:   pad 1  addiu $t6,$at,place - 2     pad 2 stick  lh $t8,0($gp)     pad 3  j 0x8029F630, which is  sh $t8,2($t6); jr $ra   (cur_obj_enable_rendering, US)
So one frame writes one halfword of stage 1 (start/stage1.S). Stage 1 takes the loader (start/loader.c) from the sticks of pads 1 and 2, 4 bytes per read, last word first.
start/start_us.json has all reads up to there: the way through the game was recorded, stage 1 is in it. compile.py checks that it still is the one of start/stage1.S.
"""
import binascii
import json
import pathlib
import struct

HERE = pathlib.Path(__file__).resolve().parent.parent / "start"
STAGE1, LOADER, LOADER_SIZE = 0x8032FC40, 0x801CDC00, 0x400
AT, STORE = 0x80330024, 0x8029F630
MAGIC, SEED = b"COIN", 0xB704CE
BLOCK, SENT = 48, 51  # bytes of a block of the data device: content, with checksum
CELL = 2300           # ns per bit of the device
SYNC = (0, 0x430F494E, 0x530F5452, 0x450F414D)  # src/stream.c
ROM_SHA1 = "9bef1128717f958171a4afac3ed78ee2bb4e86ce"
STATUS = bytes((5, 0, 2))


def jump(a): return 0x08000000 | a >> 2 & 0x3FFFFFF


def fixed():
    """-> four lists of words, number of the first read that the CPU runs"""
    J = json.loads((HERE / "start_us.json").read_text())
    return [[int(v, 16) for v in x] for x in J["pads"]], J["pads_run"]


def stage1_words(stage1, rom):
    """the frames that write stage 1: [(pad 1, pad 2, pad 3, pad 4)]"""
    old = rom[STAGE1 - 0x80246000 + 0x1000:]
    return [(0x242E0000 | (STAGE1 + i - 2 - AT) & 0xFFFF, 0x8798, jump(STORE), stage1[i] << 8 | stage1[i + 1]) for i in range(0, len(stage1), 2) if stage1[i:i + 2] != old[i:i + 2]]


def loader_words(loader):
    """4 bytes per read in the sticks of pads 1 and 2, last word first"""
    loader = loader.ljust(LOADER_SIZE, b"\0")
    return [(v >> 16, v & 0xFFFF, 0, 0) for v in reversed(struct.unpack(f">{LOADER_SIZE // 4}I", loader))]


def rolling(values):
    s = 0
    for v in values:
        s = ((s << 1 | s >> 31) + v) & 0xFFFFFFFF
    return s


def header(first, to, unpack, entry, mode, stream_to, stream):
    """struct Header of start/transfer.h, the part that travels: 48 bytes"""
    return struct.pack(">4s11I", MAGIC, len(first), to, unpack, entry, 0 if mode == 0 else rolling(struct.unpack(f">{len(first) // 4}I", first)), mode, stream_to, len(stream), 0 if mode == 0 else rolling(stream), 1 + -(-len(first) // BLOCK) if mode == 0 else 0, 0)


def crc_table():
    out = []
    for i in range(256):
        c = i << 16
        for _ in range(8):
            c = c << 1 ^ (0x1864CFB if c & 0x800000 else 0)
        out.append(c)
    return out


def blocks(head, first, stream):
    """what the data device sends: 48 bytes and a CRC-24 per block. The start value of the CRC holds the number of the block"""
    T, out = crc_table(), bytearray()
    raw = head + first + bytes(-len(first) % BLOCK) + stream + bytes(-len(stream) % BLOCK)
    assert len(raw) // BLOCK < 65536  # the console says the place with 16 bits
    for n in range(len(raw) // BLOCK):
        b, c = raw[BLOCK * n:BLOCK * n + BLOCK], SEED ^ n
        for v in b:
            c = (c << 8 ^ T[c >> 16 ^ v]) & 0xFFFFFF
        out += b + c.to_bytes(3, "big")
    return bytes(out)


def pad_words(head, first, stream):
    """the same for four replay devices: the first part 15 bytes per read in all four, the second part 11 bytes per read in pads 2 to 4 -> four lists, reads of the first part"""
    P = [[], [], [], []]
    raw = head + bytes(8) + struct.pack(">I", sum(struct.unpack(">12I", head)) & 0xFFFFFFFF) + first
    raw += bytes(-len(raw) % 15)
    for o in range(0, len(raw), 15):
        d, low = raw[o:o + 15], int.from_bytes(raw[o + 12:o + 15], "big")
        for k in range(4):
            P[k].append(d[3 * k + 2] << 24 | (low >> 18 - 6 * k & 63) << 16 | d[3 * k] << 8 | d[3 * k + 1])
    for k in range(4):  # the loader's last read is thrown away
        P[k].append(0)
    count = len(P[0])
    for k in range(4):
        P[k] += [0, SYNC[k]]
    raw = stream + bytes(-len(stream) % 11)
    for o in range(0, len(raw), 11):
        d = raw[o:o + 11]
        low = (d[9] << 8 | d[10]) << 2
        P[0].append(0)
        for k in range(3):
            P[k + 1].append(d[3 * k + 2] << 24 | (low >> 12 - 6 * k & 63) << 16 | d[3 * k] << 8 | d[3 * k + 1])
    return P, count


def mio0(data):
    """MIO0 packing for the game's own decompress(). Greedy with one step of looking ahead"""
    n, i, table = len(data), 0, {}
    bits, pairs, raw = [], bytearray(), bytearray()

    def find(p):
        best = (0, 0)
        for q in reversed(table.get(data[p:p + 3], ())):
            if p - q > 4096:
                break
            k = 3
            while k < 18 and p + k < n and data[q + k] == data[p + k]:
                k += 1
            if k > best[0]:
                best = (k, p - q)
                if k == 18:
                    break
        return best

    def add(p):
        L = table.setdefault(data[p:p + 3], [])
        L.append(p)
        if len(L) > 64:
            del L[:32]
    while i < n:
        k, d = find(i) if i + 3 <= n else (0, 0)
        if 3 <= k < 18 and i + 4 <= n:
            add(i)
            if find(i + 1)[0] > k + 1:
                k = 0
            table[data[i:i + 3]].pop()
        if k >= 3:
            bits.append(0)
            pairs += struct.pack(">H", (k - 3) << 12 | d - 1)
            for p in range(i, i + k):
                add(p)
            i += k
        else:
            bits.append(1)
            raw.append(data[i])
            add(i)
            i += 1
    bits += [0] * (-len(bits) % 32)
    lay = b"".join(struct.pack(">I", int("".join(map(str, bits[p:p + 32])), 2)) for p in range(0, len(bits), 32))
    a = 16 + len(lay)
    out = b"MIO0" + struct.pack(">3I", n, a, a + len(pairs)) + lay + bytes(pairs) + bytes(raw)
    return out + bytes(-len(out) % 4)


# ---- the two files

def n64replay(pads, data, facts):
    """docs/DEVICE.md. facts: what a player wants to know, in the free rest of the first 512 bytes"""
    reads = b"".join(struct.pack(">4I", *x) for x in zip(*pads))
    at = 512 + len(reads) + -len(reads) % 512
    head = b"N64REPLY" + struct.pack(">I", 2) + bytes.fromhex(ROM_SHA1) + struct.pack(">6I", 512, len(pads[0]), binascii.crc32(reads), at, len(data) // SENT, binascii.crc32(data)) + STATUS + b"\0" + bytes(4) + struct.pack(">3I", CELL, 2, SENT)
    text = json.dumps(facts, separators=(",", ":")).encode()
    assert len(head) + len(text) < 512, len(text)
    return (head + text).ljust(512, b"\0") + reads + bytes(at - 512 - len(reads)) + data


def m64(pads, facts, rom):
    """Mupen64 movie, version 3 of the format: starts at power-on, four controllers, one sample per controller and read"""
    n = len(pads[0])
    text = json.dumps(facts, separators=(",", ":")).encode()
    assert len(text) < 256, len(text)
    head = bytearray(1024)
    struct.pack_into("<4sIIIIBBHIHHI", head, 0, b"M64\x1A", 3, 0x434F494E, 0xFFFFFFFF, 0, 60, 4, 0, 4 * n, 2, 0, 0xF)
    head[0xC4:0xE4] = rom[0x20:0x34].rstrip().ljust(32, b"\0")
    head[0xE4:0xE8], head[0xE8:0xEA] = rom[0x10:0x14][::-1], struct.pack("<H", rom[0x3E])
    head[0x222:0x222 + 222] = b"Coin Operated. Start with input from TASVideos 3264M".ljust(222, b"\0")
    head[0x300:0x400] = text.ljust(256, b"\0")
    return bytes(head) + b"".join(struct.pack(">4I", *x) for x in zip(*pads))


def read(path):
    """a replay file or a movie -> four lists of words, data of the device or b"", facts"""
    d = pathlib.Path(path).read_bytes()
    if d[:8] == b"N64REPLY":
        assert struct.unpack_from(">I", d, 8)[0] == 2, "another version of the replay file"
        pa, pn, pc, ba, bn, bc = struct.unpack_from(">6I", d, 32)
        cell, port, size = struct.unpack_from(">3I", d, 64)
        reads, data = d[pa:pa + 16 * pn], d[ba:ba + size * bn]
        assert port == 2 and size == SENT and binascii.crc32(reads) == pc and binascii.crc32(data) == bc, "the replay file is damaged"
        facts = {**json.loads(d[76:512].rstrip(b"\0")), "cell": cell / 1000}
    else:
        assert d[:4] == b"M64\x1A", "neither a replay file nor a movie"
        reads, data, facts = d[1024:], b"", json.loads(d[0x300:0x400].rstrip(b"\0"))
    w = struct.unpack(f">{len(reads) // 4}I", reads)
    return [list(w[k::4]) for k in range(4)], data, facts
