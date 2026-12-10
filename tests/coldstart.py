"""Cold starts and now.json (nadir-codex #137200/#137202, theone #137198).
1. A station that restarted at C: replay with the archived cold start equals the emitted PCM bit for bit;
   replay that ignores it (a warm render through C) does not, which is the gap this closes.
2. A window that overlaps samples the station never emitted is refused (exit 5).
3. Frozen clock: every now.json snapshot satisfies its own equations, and slot_index advances exactly once
   per scheduled boundary."""
import sys, os, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from synth import Radio, SR
from replay import render, check_gaps, WindowError

T = 499150 * 3600 + 1200                 # an hour with no voice cache: pure synth, deterministic
C = T + 20                               # the station restarts here (grid-aligned, as the server does)
def emit(t, secs):
    r = Radio(t); return np.concatenate([r.render(2.0) for _ in range(int(secs // 2))], axis=1)
station = np.concatenate([emit(T, 20), emit(C, 12)], axis=1)
q = lambda x: (x.T.clip(-1, 1) * 32767).astype("<i2")
a, b = (T + 5) * SR, (T + 30) * SR
cs = [{"sample": T * SR, "why": "process start"}, {"sample": C * SR, "why": "process start"}]
want = q(station[:, a - T * SR: b - T * SR])
got, _ = render(a, b, cs=cs)
warm, _ = render(a, b, cs=cs[:1])
d_cold = int((q(got) != want).any(axis=1).sum()); d_warm = int((q(warm) != want).any(axis=1).sum())
bad = 0
ok = d_cold == 0; bad += not ok; print("PASS" if ok else "FAIL", "replay with the cold start: %d of %d samples differ" % (d_cold, b - a))
ok = d_warm > 0; bad += not ok; print("PASS" if ok else "FAIL", "replay ignoring it: %d samples differ (must be > 0)" % d_warm)

gap = [{"sample": C * SR, "why": "process start", "gap_from_sample": (C - 7) * SR}]
for (lo, hi, want_code) in [((C - 10) * SR, (C - 7) * SR, None), ((C - 8) * SR, (C - 6) * SR, 5), (C * SR, (C + 1) * SR, None)]:
    try:
        check_gaps(lo, hi, gap); code = None
    except WindowError as e:
        code = e.code
    ok = code == want_code; bad += not ok
    print("PASS" if ok else "FAIL", "gap [C-7s,C) vs window [%+gs,%+gs): %s" % ((lo - C * SR) / SR, (hi - C * SR) / SR, code or "ok"))

r = Radio(T); prev = None; changes = 0; viol = []
for _ in range(60):                      # 120 s of programme time, several slot boundaries
    r.render(2.0); n = r.now
    el = n["t"] - n["movement_started_utc"]
    if abs(el - n["elapsed_in_movement"]) > 0.05: viol.append(("elapsed", n["t"]))
    if n["slot_index"] != math.floor(el / n["slot_seconds"] + 1e-9): viol.append(("index", n["t"]))
    if not (n["slot_started_utc"] - 1e-3 <= n["t"] < n["next_slot_utc"] + 1e-3): viol.append(("contains", n["t"]))
    if abs(n["slot_started_utc"] + n["slot_seconds"] - n["next_slot_utc"]) > 1e-3: viol.append(("width", n["t"]))
    if prev is not None:
        if n["slot_index"] not in (prev, prev + 1): viol.append(("skip", n["t"]))
        changes += n["slot_index"] == prev + 1
    prev = n["slot_index"]
expect = math.floor((T + 120 - 2 - (T // 3600) * 3600) / r.now["slot_seconds"]) - math.floor((T - (T // 3600) * 3600) / r.now["slot_seconds"])
ok = not viol and changes == expect; bad += not ok
print("PASS" if ok else "FAIL", "now.json: 60 snapshots, 0 equation violations (%d), slot_index advanced %d times, scheduled %d" % (len(viol), changes, expect), viol[:3])
sys.exit(bad)
