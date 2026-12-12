"""Reset selection (theone #138050): two legal resets inside the pre-roll, the clip starts 1 sample after the second.
Replay must start cold at the later one, whatever order the cold starts arrive in.
- reference: fresh Radio at the second reset c2
- both orders of the cold-start list give the reference, and render() leaves the caller's list as it was
- negative control: drop the second reset -> the clip must differ (otherwise the fixture can't see a missed reset)
- second control: keep only the second reset -> equals the reference (the first one has no effect here)"""
import sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from synth import Radio, SR, GRID
from replay import render

T = 499150 * 3600 + 1200                 # pure-synth hour, as reset.py
C1, C2 = T + 40, T + 60                  # 20 s apart, both on the 2 s grid, both within the 50 s pre-roll of a
a, b = C2 * SR + 1, (C2 + 6) * SR - 77
q = lambda x: (x.T.clip(-1, 1) * 32767).astype("<i2")
cs = [{"sample": C1 * SR, "why": "process start"}, {"sample": C2 * SR, "why": "process start"}]
r = Radio(C2); ref = np.concatenate([r.render(GRID) for _ in range(4)], axis=1)[:, a - C2 * SR: b - C2 * SR]
bad = 0
def check(ok, msg):
    global bad; bad += not ok; print("PASS" if ok else "FAIL", msg)
diff = lambda x: int((q(x) != q(ref)).any(axis=1).sum())
import copy
for name, lst in [("sorted", cs), ("reversed", cs[::-1])]:
    before = copy.deepcopy(lst)
    d = diff(render(a, b, cs=lst)[0]); check(d == 0, "%s cold starts: %d of %d samples differ from fresh at c2" % (name, d, b - a))
    # theone #138142: a sorted copy and an in-place sort both fix the audio; only the copy leaves the caller's record alone
    check(lst == before, "%s list left in the caller's order after render()" % name)
d = diff(render(a, b, cs=cs[:1])[0]); check(d > 0, "control, second reset dropped: %d of %d differ (must be > 0)" % (d, b - a))
d = diff(render(a, b, cs=cs[1:])[0]); check(d == 0, "only the second reset: %d differ" % d)
sys.exit(bad)
