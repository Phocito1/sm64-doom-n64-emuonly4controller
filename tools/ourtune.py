"""Our own song for the title and the first level: "Coin Operated". 40 bars, D minor, 132 beats per minute, 73 seconds, then it starts again.

Everything leans on one rhythm, 3+3+6+2+2 sixteenths: the theme in brass, later an octave higher in the square synth. The riff keeps D and lets a line
walk down over it (Ab G F Eb, C Bb A Ab).
    bars  1-8   riff          9-16  theme          17-24  riff with hits, moving up          25-32  half speed: choir, organ pipes, bells          33-40  theme again, all of it

Notes: the bars, then | and notes with their length in sixteenths. "+" chord, "-" rest, "!" loud, "," soft. C4 is middle C.
Drums: one letter per sixteenth, X loud, x normal, o soft.
"""
import midi2seq
from midi2seq import DRUM, Part

BPM, BARS = 132, 40
STEP = midi2seq.PPQ // 4
LENGTH = BARS * 16 * STEP
LOUD = {"!": 127, "": 108, ",": 84, "X": 127, "x": 108, "o": 78}

CHUG = """
1 3 5 7 17 19 | D2:2 D2:1 D2:1 -:2 D2:1 D2:1 -:2 D2:1 -:2 D2:1 -:2
2 4 6 18      | D2:2 D2:1 D2:1 -:2 D2:1 D2:1 -:2 D2:1 -:2 D2:1 -:2
8 20          | D2:2 D2:1 D2:1 -:2 D2:1 D2:1 -:8
9 10          | D2:2 D2:1 D2:2 D2:1 D2:2 D2:2 D2:1 D2:2 D2:1 D2:2
11 12         | Eb2:2 Eb2:1 Eb2:2 Eb2:1 Eb2:2 Eb2:2 Eb2:1 Eb2:2 Eb2:1 Eb2:2
13 14         | G2:2 G2:1 G2:2 G2:1 G2:2 G2:2 G2:1 G2:2 G2:1 G2:2
15            | Ab2:2 Ab2:1 Ab2:2 Ab2:1 Ab2:2 Ab2:2 Ab2:1 Ab2:2 Ab2:1 Ab2:2
16            | A2:2 A2:1 A2:2 A2:1 A2:2 A2:2 A2:1 A2:1 -:4
21 22         | F2:2 F2:1 F2:1 -:2 F2:1 F2:1 -:2 F2:1 -:2 F2:1 -:2
23            | G2:2 G2:1 G2:1 -:2 G2:1 G2:1 -:2 G2:1 -:2 G2:1 -:2
24            | A2:2 A2:1 A2:1 -:2 A2:1 A2:1 -:8
"""
SAW = """
1 3 5 7 17 19 | -:4 Ab2+Eb3:2! -:2 G2+D3:2 -:1 F2+C3:2 -:1 Eb2+Bb2:2
2 4 6 18      | -:4 C3+G3:2! -:2 Bb2+F3:2 -:1 A2+E3:2 -:1 Ab2+Eb3:2
8 20          | -:4 C3+G3:2! -:2 Bb2+F3:3 A2+E3:3 Ab2+Eb3:2
21            | -:4 B2+F#3:2! -:2 Bb2+F3:2 -:1 Ab2+Eb3:2 -:1 F#2+C#3:2
22            | -:4 Eb3+Bb3:2! -:2 Db3+Ab3:2 -:1 C3+G3:2 -:1 B2+F#3:2
23            | -:4 Db3+Ab3:2! -:2 C3+G3:2 -:1 Bb2+F3:2 -:1 Ab2+Eb3:2
24            | -:4 A2+E3:2! -:2 A2+E3:3! A2+E3:3! A2+E3:2!
33 37         | D3+A3:3! D3+A3:3 D3+A3:2 D3+A3:3! D3+A3:3 D3+A3:2
34            | C3+G3:3! C3+G3:3 C3+G3:2 C3+G3:3! C3+G3:3 C3+G3:2
35            | Bb2+F3:3! Bb2+F3:3 Bb2+F3:2 Bb2+F3:3! Bb2+F3:3 Bb2+F3:2
36            | A2+E3:3! A2+E3:3 A2+E3:2 A2+E3:3! A2+E3:3 A2+E3:2
38            | F2+C3:3! F2+C3:3 F2+C3:2 F2+C3:3! F2+C3:3 F2+C3:2
39            | G2+D3:3! G2+D3:3 G2+D3:2 G2+D3:3! G2+D3:3 G2+D3:2
40            | A2+E3:3! A2+E3:3 A2+E3:2 A2+E3:8!
"""
SLAP = """
1 3 5 7 17 19 | D1:4! Ab1:4 G1:3 F1:3 Eb1:2
2 4 6 18      | D1:4! C2:4 Bb1:3 A1:3 Ab1:2
8 20          | D1:4! C2:4 Bb1:3 A1:3 Ab1:2
9 10          | D1:3! D2:3 D1:2 D1:3 D2:3 C2:2
11 12         | Eb1:3! Eb2:3 Eb1:2 Eb1:3 Eb2:3 Bb1:2
13 14         | G1:3! G2:3 G1:2 G1:3 D2:3 Bb1:2
15            | Ab1:3! Ab2:3 Ab1:2 Ab1:3 Eb2:3 C2:2
16            | A1:3! A2:3 A1:2 E1:3 G1:3 A1:2
21            | F1:4! B1:4 Bb1:3 Ab1:3 F#1:2
22            | F1:4! Eb2:4 Db2:3 C2:3 B1:2
23            | G1:4! Db2:4 C2:3 Bb1:3 Ab1:2
24            | A1:4! A1:4 A1:3! A1:3! A1:2!
33 37         | D1:2! D2:1 D1:2 D2:1 D1:2 D1:2! D2:1 D1:2 D2:1 D1:2
34            | C1:2! C2:1 C1:2 C2:1 C1:2 C1:2! C2:1 C1:2 C2:1 C1:2
35            | Bb1:2! Bb2:1 Bb1:2 Bb2:1 Bb1:2 Bb1:2! Bb2:1 Bb1:2 Bb2:1 Bb1:2
36            | A1:2! A2:1 A1:2 A2:1 A1:2 A1:2! A2:1 A1:2 G2:1 E2:2
38            | F1:2! F2:1 F1:2 F2:1 F1:2 F1:2! F2:1 F1:2 F2:1 F1:2
39            | G1:2! G2:1 G1:2 G2:1 G1:2 G1:2! G2:1 G1:2 G2:1 G1:2
40            | A1:2! A2:1 A1:2 A2:1 A1:2 A1:8!
"""
THEME = """
9  | D4:3! F4:3 A4:6 G4:2 F4:2
10 | E4:3 F4:3 D4:10
11 | Eb4:3! G4:3 Bb4:6 A4:2 G4:2
12 | A4:3 Bb4:3 G4:10
13 | G4:3! Bb4:3 D5:6 C5:2 Bb4:2
14 | C5:3 D5:3 Bb4:6 G4:4
15 | Ab4:3! C5:3 Eb5:6 D5:2 C5:2
16 | C#5:3! E5:3 A4:6 -:4
"""
HITS = """
1 17  | Bb2:6! -:10
18    | -:10 Bb2:3 C3:3
20    | -:8 Ab2:3! Bb2:3! C3:2!
22    | -:10 Db3:3 Eb3:3
24    | -:8 A2:3! A2:3! A2:2!
"""
MONKS = """
5 6 7 | D3:16
8     | Eb3:16
25 26 | D3:16!
27 28 | Bb2:16!
29 30 | G3:16!
31 32 | A2:16!
"""
PIPES = """
25 | F4:12 E4:4
26 | D4:16
27 | F4:12 G4:4
28 | Bb4:16
29 | A4:6 Bb4:6 G4:4
30 | F4:6 G4:6 D4:4
31 | E4:16
32 | C#4:6 E4:6 G4:4
"""
BELLS = """
25 26 | D5:2 A5:2, F5:2, D5:2 A5:2, E5:2, D5:2 F5:2,
27 28 | D5:2 Bb5:2, F5:2, D5:2 Bb5:2, G5:2, D5:2 F5:2,
29 30 | D5:2 Bb5:2, G5:2, D5:2 A5:2, G5:2, D5:2 G5:2,
31    | E5:2 A5:2, B5:2, E5:2 A5:2, G5:2, E5:2 A5:2,
32    | C#5:2 A5:2, E5:2, C#5:2 G5:2, E5:2, C#5:2 E5:2,
"""
SYNTH = """
33 | D5:3! F5:3 A5:6 G5:2 F5:2
34 | E5:3 F5:3 G5:4 E5:3 C5:3
35 | D5:3! F5:3 Bb5:6 A5:2 F5:2
36 | G5:3 E5:3 C#5:4 E5:6
37 | F5:3! E5:3 D5:4 A5:6
38 | C6:3 A5:3 F5:4 G5:3 A5:3
39 | Bb5:3! A5:3 G5:4 F5:3 D5:3
40 | E5:3 F5:3 E5:2 C#5:8
"""
STRINGS = """
9 10  | D3+F3+A3:16
11 12 | Eb3+G3+Bb3:16
13 14 | D3+G3+Bb3:16
15    | Eb3+Ab3+C4:16
16    | E3+A3+C#4:12 -:4
33 37 | F4+A4:16
34    | E4+G4:16
35    | F4+Bb4:16
36    | E4+A4:16
38    | F4+C5:16
39    | G4+Bb4:16
40    | E4+A4:16
"""
KIT = {
    "kick": """
1 2 3 4 5 6 7 17 18 19 21 22 23 | X..x..x...x.....
8 20                            | X..x..x.x..x..x.
9 10 11 12 13 14 15             | X.x...x.X..x..x.
16                              | X.x...x.X.......
24                              | X..x....X..X..X.
33 34 35 36 37 38 39            | X..x..x.X..x..x.
40                              | X..x..x.X.......
""",
    "boom": """
25 26 27 28 29 30 | X..o......x.....
31                | X..o....x..o....
""",
    "snare": """
1 2 3 4 5 6 7 17 18 19 21 22 23    | ....X.......X...
9 10 11 12 13 14 15 33 34 35 37 38 | ....X.......X..o
8                                  | ....X.......X.xx
20 39                              | ....X.......X.XX
16                                 | ....X....o.oxxXX
24                                 | ....X...X..X..X.
36                                 | ....X..o.o..X.xx
31                                 | o...o...o...o.o.
32                                 | o.o.o.o.oooxxxXX
40                                 | ....X...........
""",
    "timpani": """
25 26 27 28 29 30 | X..x..o.........
31                | X.o...o.X.o...o.
32                | X.o...o.X.o.o.oo
""",
    "metal": """
25 26 27 28 29 30 | ....x.......o...
""",
    "closed": """
1 2 3 4 5 6 7 17 18 19 21 22 23 | x.o.x.o.x.o.x...
9 10 11 12 13 14 15             | x.o.x.o.x.o.x.o.
8 20                            | x.o.x.o.x.......
""",
    "open": """
1 2 3 4 5 6 7 17 18 19 21 22 23 | ..............x.
""",
    "ride": """
33 37          | ..x.x.x.x.x.x.x.
34 35 36 38 39 | x.x.x.x.x.x.x.x.
40             | x.x.x.x.........
""",
    "crash": """
1 5 9 13 17 21 33 35 37 39 | X...............
""",
    "deep": """
25 29 | x...............
""",
    "tom5": """
40 | ........XX......
""",
    "tom4": """
40 | ..........xx....
""",
    "tom3": """
40 | ............X...
""",
    "tom1": """
40 | .............xXX
""",
}
SEMITONE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def pitch(name):
    """"Eb3" -> pitch of the game, where 39 is middle C"""
    return SEMITONE[name[0]] + name.count("#") - name.count("b") + 12 * int(name[-1]) - 9


def bars(text):
    for line in text.strip().splitlines():
        numbers, what = line.split("|")
        for bar in numbers.split():
            yield (int(bar) - 1) * 16, what.strip()


def tune(text, gap=0):
    """gap: ticks of silence at the end of every note"""
    out = []
    for at, what in bars(text):
        end = at + 16
        for word in what.split():
            names, length = word.split(":")
            mark = length.lstrip("0123456789")
            n = int(length[:len(length) - len(mark)])
            if names != "-":
                out += [(at * STEP, (at + n) * STEP - gap, pitch(x), LOUD[mark]) for x in names.split("+")]
            at += n
        assert at == end, f"not 16 sixteenths: {what}"
    return sorted(out)


def beat(names):
    out = []
    for name in names:
        for at, what in bars(KIT[name]):
            assert len(what) == 16, what
            out += [((at + i) * STEP, (at + i) * STEP + 6, DRUM[name], LOUD[x]) for i, x in enumerate(what) if x != "."]
    return sorted(out)


def parts():
    return [
        Part("drums", beat(["kick", "boom", "snare", "tom1", "tom3", "tom4", "tom5", "timpani"]), 100, 64, 8, 10),
        Part("drums", beat(["metal", "closed", "open", "ride", "crash", "deep"]), 70, 64, 10, 4),
        Part("slap", tune(SLAP, 1), 125, 64, 4, 9),
        Part("chug", tune(CHUG), 105, 58, 6, 8),
        Part("saw", tune(SAW, 2), 95, 70, 8, 7),
        Part("brass", tune(THEME, 2), 105, 64, 22, 8),
        Part("square", tune(SYNTH, 2), 90, 64, 26, 8),
        Part("strings", tune(STRINGS), 45, 44, 20, 5),
        Part("monks", tune(MONKS, 6), 70, 64, 30, 5),
        Part("pipes", tune(PIPES, 2), 100, 64, 34, 7),
        Part("gamelan", tune(BELLS), 85, 96, 40, 6),
        Part("hit", tune(HITS), 100, 64, 18, 7),
    ]


def song():
    every = parts()
    assert not midi2seq.limit(every), "too many notes at once"
    return midi2seq.write(every, LENGTH, BPM)
