"""Where the time goes, frame by frame, at one place: python tools/timing.py E1M1 [x,y,angle] [frames]"""
import sys
import run, levels

def main():
    g = run.Game()
    names = levels.Wad().levels()
    g.start(names.index(sys.argv[1]), 2)
    if len(sys.argv) > 2 and "," in sys.argv[2]:
        x, y, a = map(float, sys.argv[2].split(","))
        g.write("player", 0, x), g.write("player", 4, y), g.write("player", run.YAW, int(a / 360 * 65536) << 16 | 100)
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 60
    P = PROF
    for i in range(n):
        v = g.e.vi
        g.step()
        t = lambda k, at: (g.e.u32(P + k * SIZE + at) << 32 | g.e.u32(P + k * SIZE + at + 4)) / 46875
        k = max((0, 1), key=lambda k: min(t(k, 40), t(k, 64)))
        game = [t(k, 8 + 8 * j) for j in range(5)]
        gfx = [t(k, 48 + 8 * j) for j in range(3)]
        if i % 6 == 0:
            m = [g.e.u16(g.box + 24 + 2 * j) / 1000 for j in range(4)]
            print(f"frame {i}: {g.e.vi - v} video frames; script {game[1] - game[0]:.1f} drawing {game[2] - game[1]:.1f} wait {game[3] - game[2]:.1f} {game[4] - game[3]:.1f}; RSP {gfx[1] - gfx[0]:.1f} RDP {gfx[2] - gfx[0]:.1f}; ours {m} vertices {g.e.u32(g.box + 16)}")

PROF, SIZE = 0x8033C390, 200  # gProfilerFrameData, two of struct ProfilerFrameData
if __name__ == "__main__":
    main()