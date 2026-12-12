"""Block phase under arbitrary replay starts (theone #137978).
A clip asked to start just before / just after a 2 s gain-block boundary (and mid-block, and on an odd second)
must equal a slice of one uninterrupted render. Negative control: a renderer that starts its own block grid at
the requested second (no rounding to the global grid) must NOT match, or the test proves nothing."""
import sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from synth import Radio, SR, GRID
from replay import render, PREROLL

T = 499150 * 3600 + 1200                 # hour with no voice cache: pure synth, deterministic (as coldstart.py)
r = Radio(T); ref = np.concatenate([r.render(GRID) for _ in range(80)], axis=1)   # 160 s uninterrupted
q = lambda x: (x.T.clip(-1, 1) * 32767).astype("<i2")
B = T + 100                              # a block boundary (T is even), 100 s in: pre-roll fits inside ref
cases = [("1 sample before boundary", B * SR - 1), ("1 sample after", B * SR + 1),
         ("10 ms before", B * SR - SR // 100), ("10 ms after", B * SR + SR // 100),
         ("mid-block (odd second)", (B + 1) * SR), ("0.37 s into block", B * SR + int(0.37 * SR))]
L = 6 * SR; bad = 0
for name, a in cases:
    got, _ = render(a, a + L, cs=[{"sample": T * SR, "why": "process start"}])
    d = int((q(got) != q(ref[:, a - T * SR: a - T * SR + L])).any(axis=1).sum())
    ok = d == 0; bad += not ok
    print("PASS" if ok else "FAIL", "%-26s %d of %d samples differ" % (name, d, L))

# negative control: own grid at the requested (odd) second, same pre-roll length, crop after
a = (B + 1) * SR; t0 = B + 1 - PREROLL             # B even, PREROLL even: t0 odd, block edges shifted by 1 s
assert t0 % 2 == 1, t0                   # 12.12: first version had t0 = B - 50 (even) and the control matched: it tested nothing
rr = Radio(t0); x = np.concatenate([rr.render(GRID) for _ in range(30)], axis=1)
got = x[:, a - t0 * SR: a - t0 * SR + L]
d = int((q(got) != q(ref[:, a - T * SR: a - T * SR + L])).any(axis=1).sum())
ok = d > 0; bad += not ok
print("PASS" if ok else "FAIL", "control: own grid at odd second, %d samples differ (must be > 0)" % d)
sys.exit(bad)
