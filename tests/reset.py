"""Reset contract at an archived cold start (theone #137986/#137990, nadir-codex #137988/#137992).
Contract: a cold start at sample c is a hard reset (a fresh Radio: no follower, reverb or voice state carried) and
is legal only on the global 2 s grid (the server makes them with grid_align). Half-open intervals throughout.
1. Partition: render([a,b)) with the reset equals render([a,c)) || render([c,b)) bit for bit.
2. No leak: [c,b) equals a fresh Radio started at c, and differs from a warm render carried through c
   (control: if it matched, the reset would be invisible and test 1 would prove nothing).
3. Off-grid: a cold start at c+1 sample, at c+1 s (odd second) is refused (exit code 7) before rendering;
   an on-grid reset is accepted. Nothing is mutated by the refusal (render is pure: same call after = same PCM)."""
import sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from synth import Radio, SR, GRID
from replay import render, WindowError

T = 499150 * 3600 + 1200                 # hour with no voice cache: pure synth, deterministic (as coldstart.py)
C = T + 60                               # reset 60 s in: the follower has a full 30 s history to (wrongly) carry
S = int(GRID * SR)
assert (C * SR) % S == 0
q = lambda x: (x.T.clip(-1, 1) * 32767).astype("<i2")
cs = [{"sample": T * SR, "why": "process start"}, {"sample": C * SR, "why": "process start"}]
a, c, b = (T + 50) * SR + 123, C * SR, (C + 8) * SR - 77      # a and b off-grid on purpose; c on it
bad = 0
def check(ok, msg):
    global bad; bad += not ok; print("PASS" if ok else "FAIL", msg)

whole, _ = render(a, b, cs=cs)
left, _ = render(a, c, cs=cs)
right, _ = render(c, b, cs=cs)
d = int((q(whole) != q(np.concatenate([left, right], axis=1))).any(axis=1).sum())
check(d == 0, "partition at the reset: %d of %d samples differ (first two around c: r-1, r)" % (d, b - a))
i = c - a
check(bool((q(whole[:, i - 1:i + 1]) == q(np.concatenate([left[:, -1:], right[:, :1]], axis=1))).all()),
      "samples c-1 and c match the split halves")

r = Radio(C); fresh = np.concatenate([r.render(GRID) for _ in range(5)], axis=1)[:, : b - c]
d = int((q(right) != q(fresh)).any(axis=1).sum())
check(d == 0, "post-reset [c,b) equals a fresh Radio at c: %d differ" % d)
w = Radio(T); warm = np.concatenate([w.render(GRID) for _ in range(35)], axis=1)
warm = warm[:, c - T * SR: b - T * SR]
d = int((q(right) != q(warm)).any(axis=1).sum())
check(d > 0, "control: warm render through c differs in %d of %d samples (must be > 0)" % (d, b - c))

for name, off in [("1 sample after c", 1), ("1 sample before c", -1), ("odd second", SR)]:
    bad_cs = [cs[0], {"sample": c + off, "why": "test"}]
    try:
        render(a, b, cs=bad_cs); check(False, "off-grid reset %s accepted" % name)
    except WindowError as e:
        check(e.code == 7, "off-grid reset %s refused (code %d)" % (name, e.code))
again, _ = render(a, b, cs=cs)
check(bool((q(again) == q(whole)).all()), "after refusals the same call gives the same PCM")
sys.exit(bad)
