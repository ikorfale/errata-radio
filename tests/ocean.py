"""ocean.py without the network: gaps, block mixing, clip restore, report filter."""
import json, os, sys, tempfile
os.environ["RADIO_OCEAN"] = D = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import ocean
from ocean import SR, SECS
bad = 0
def t(name, ok):
    global bad
    bad += not ok
    print("ok  " if ok else "FAIL", name)
hs = range(499424, 499424 + 72)
t("no visit touches a phrase or a transmission", not any(s - h * 3600 < e and s - h * 3600 + SECS > b
  for h in hs for s, _ in ocean.visits(h) for b, e in ocean.busy(h)))
s0 = ocean.visits(499400)[0][0]
r = np.random.default_rng(1)
y = (r.standard_normal((2, SECS * SR)) * 0.05 * 32767).astype("<i2")
np.save("%s/%d.npy" % (D, s0), y)
json.dump({"start_utc": s0, "completed": True}, open("%s/%d.json" % (D, s0), "w"))
f = y.astype(np.float32) / 32767
ocean._cur.update({"start": s0 * SR, "y": f, "info": {"kind": "live"}})
a = s0 - 4
x = r.standard_normal((2, (SECS + 8) * SR)) * 0.1
whole = ocean.apply(x, a * SR, s0 * SR, f)
parts = [ocean.mix(x[:, i:i + 2 * SR], a + i // SR) for i in range(0, x.shape[1], 2 * SR)]
t("2 s blocks give the same samples as one pass", np.array_equal(np.concatenate([p[0] for p in parts], 1), whole))
t("silent outside the visit", np.array_equal(whole[:, :4 * SR], x[:, :4 * SR]) and np.array_equal(whole[:, -4 * SR:], x[:, -4 * SR:]))
t("now.json entry only during the visit", [bool(p[1]) for p in parts] == [False] * 2 + [True] * (SECS // 2) + [False] * 2)
i = 34 * SR
t("a clip gets the same ocean back", np.array_equal(ocean.restore(x[:, i:i + 20 * SR], a * SR + i), whole[:, i:i + 20 * SR]))
json.dump({"start_utc": s0, "completed": False}, open("%s/%d.json" % (D, s0), "w"))
try:
    ocean.restore(x[:, i:i + 20 * SR], a * SR + i); t("cut visit refused", False)
except LookupError:
    t("cut visit refused", True)
w = lambda text, c="whale": ocean.whale_score({"text": text, "category": c})
t("reports: good calls beat faint ones", w("Good calls") > w("Very faint calls"))
t("reports: doubt, denial and ships are not whales", [w("possible calls?"), w("no calls"), w("Ship noise", "vessel"), w("")] == [None] * 4)
sys.exit(bad)
