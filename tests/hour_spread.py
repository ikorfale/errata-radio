"""#1027: how much of the loudness spread inside a programme is between hours (fixable by a per-hour trim) and how much
is inside an hour (not fixable that way)? 24 hours of a fixed day, 20 s windows at minutes 2, 10, 30, 50, LUFS each.
Prints per hour the four values; summary: SD between hour means, mean SD inside an hour, and how well minute 2
(a candidate probe right after the hour starts) predicts the mean of minutes 10/30/50."""
import sys, os, json, numpy as np
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
DAY = int(sys.argv[1]) if len(sys.argv) > 1 else 1765324800
MINS = (2, 10, 30, 50)
def one(job):
    from synth import Radio
    from calib_lufs import lufs
    h, m = job; t0 = DAY + h * 3600 + m * 60
    r = Radio(t0 - 10)
    for _ in range(5): r.render(2.0)
    x = np.concatenate([r.render(2.0) for _ in range(10)], axis=1)
    return h, m, lufs(x)[0]
if __name__ == "__main__":
    with Pool(4) as p: res = p.map(one, [(h, m) for h in range(24) for m in MINS])
    tab = {}
    for h, m, v in res: tab.setdefault(h, {})[m] = v
    rows = []
    for h in range(24):
        v = [tab[h][m] for m in MINS]; rows.append(v); print(h, v, flush=True)
    a = np.array(rows); later = a[:, 1:]
    hm = later.mean(axis=1)
    print("SD of hour means (min 10/30/50):", round(float(hm.std()), 2))
    print("mean SD inside an hour (min 10/30/50):", round(float(later.std(axis=1).mean()), 2), "max range:", round(float(np.ptp(later, axis=1).max()), 2))
    err = a[:, 0] - hm
    print("probe min 2 minus hour mean: mean", round(float(err.mean()), 2), "SD", round(float(err.std()), 2), "max abs", round(float(np.abs(err).max()), 2))
    json.dump({"day": DAY, "mins": MINS, "lufs": rows}, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "hour_spread_%d.json" % DAY), "w"))
