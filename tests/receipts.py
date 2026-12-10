"""theone #137265: two receipts for one programme range, different digests. A replay equal to the cold block matches
the post-restart receipt and not the pre-restart one; selected must then be post_restart, never 'both'."""
import sys, os, hashlib
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from replay import check_receipts
lo, n = 1000, 400
rng = np.random.default_rng(1)
warm = rng.integers(-3000, 3000, (n, 2)).astype("<i2"); cold = warm.copy(); cold[:50] = 0   # cold: no reverb tail yet
d = lambda x: hashlib.sha256(x.tobytes()).hexdigest()
c = {"sample": lo, "overlap_to_sample": lo + n,
     "pre_restart_receipts": [{"from_sample": lo, "to_sample": lo + n, "sha256": d(warm)}],
     "post_restart_receipts": [{"from_sample": lo, "to_sample": lo + n, "sha256": d(cold)}]}
bad = 0
def t(name, got, want):
    global bad; ok = got == want; bad += not ok; print("PASS" if ok else "FAIL", name, got)
r = check_receipts(cold, lo, lo + n, [c])
t("two receipts, same range", sorted(x["side"] for x in r), ["post_restart", "pre_restart"])
t("cold replay matches post only", {x["side"]: x["matches"] for x in r}, {"pre_restart": False, "post_restart": True})
r = check_receipts(warm, lo, lo + n, [c])
t("warm PCM matches pre only", {x["side"]: x["matches"] for x in r}, {"pre_restart": True, "post_restart": False})
r = check_receipts(cold[1:], lo + 1, lo + n, [c])
t("window cutting the receipt: no claim", r, [])
sys.exit(bad)
