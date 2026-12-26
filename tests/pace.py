"""Pace of the live picture on a busy server, with a simulated clock. Run: cd lab/radio && ~/venv-tv/bin/python tests/pace.py
Each case: seconds of load with a given draw and send cost per frame. Audio: ffmpeg holds at most
BUF seconds of waiting sound (1024 packets of 26 ms); what does not fit is lost, and the picture cannot get ahead of the sound. Old rule = never two repeats in a row, nothing written off."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../tv2"))
from scene2 import FPS, Pace

class OldPace(Pace):
    LIMIT = 1e9
    def draw(self, n):
        self.run = 1 if self.run == 0 and self.late(n) > 2 / FPS else 0
        return self.run == 0
    def jump(self, n): return 0

BUF = 26.6

def play(cls, phases):
    t = [0.0]; p = cls(clock=lambda: t[0]); n = 1; out = []; jumped = 0; gone = 0.0
    for secs, draw, send in phases:
        t0, n0, drawn = t[0], n, 0
        while t[0] - t0 < secs:
            if p.draw(n): jumped += p.jump(n); t[0] += draw; drawn += 1
            t[0] += max(0, -p.late(n)); t[0] += send; n += 1
            gone = max(gone, t[0] - n / FPS - BUF)             # sound lost for good
            t[0] = max(t[0], n / FPS + gone)                    # no picture without sound
        out.append(((n - n0) / FPS / (t[0] - t0), drawn / (t[0] - t0), p.late(n)))
    return out, jumped, p

calm, busy, worst = (300, .025, .004), (1800, .10, .006), (600, .20, .045)
for name, ph in {"busy then calm": (calm, busy, calm), "overloaded then calm": (calm, worst, calm)}.items():
    for cls in (OldPace, Pace):
        r, j, p = play(cls, ph)
        print(f"{name:21} {cls.__name__:8}", " | ".join(f"{s:.2f}x {f:4.1f} fps drawn, {l:6.1f} s late" for s, f, l in r), f"| scene skipped {j:.0f} s")
        if cls is Pace:
            assert r[0][0] > .995 and r[0][1] > 23.5, "calm must be untouched"
            assert r[2][0] > .985 and r[2][1] > 23 and r[2][2] < .2, "must be back at full rate after the load"
            assert abs(p.lost) < 60
            if name.startswith("busy"): assert r[1][0] > .98, "real time under a busy server"
        else: assert r[2][1] < 23 or r[1][0] < .95, "the old rule must fail here, or this test shows nothing"
print("ok")
