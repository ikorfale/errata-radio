"""#1027 stage 2: simulate a FIR loudness follower on data/follower/<day>/ (from presat_capture.py).
Gain for block k (dB) = clip(S * (T_dp - L_k), -3, +3), L_k = level of the mean energy of blocks k-14..k
(30 s, block levels from zero-state K-filter, so a restart reproduces it exactly once 30 s have passed),
T_dp = median of L over that daypart's samples; ramped linearly across the block from the previous gain.
Then the same saturator as synth (tanh(1.2 x) * 0.8) and LUFS of the 20 s. Prints, per strength S:
the SD of hour means inside each programme (what #1027 wants within 1.5 LU range) and the mean SD inside an hour."""
import sys, os, json, numpy as np
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
DAY = int(sys.argv[1]) if len(sys.argv) > 1 else 1765324800
D = os.path.join(ROOT, "data", "follower", str(DAY))
WIN, BLOCKS_RAW, CLAMP = 15, 10, 3.0
STRENGTHS = (0.0, 0.4, 0.6, 0.8, 1.0)


def lvl(e): return 10 * np.log10(np.mean(e) + 1e-12)


def gains(block_db, target, s):
    e = 10 ** (np.array(block_db) / 10)
    return [float(np.clip(s * (target - lvl(e[max(0, k - WIN + 1):k + 1])), -CLAMP, CLAMP)) for k in range(len(e))]


def one(job):
    from calib_lufs import lufs
    row, target, s = job
    x = np.load(os.path.join(D, "h%02dm%02d.npz" % (row["h"], row["m"])))["presat"].astype(np.float64)
    g = gains(row["block_db"], target, s)
    n = x.shape[1] // BLOCKS_RAW; first = len(g) - BLOCKS_RAW
    env = np.concatenate([np.linspace(10 ** (g[k - 1] / 20), 10 ** (g[k] / 20), n, endpoint=False)
                          for k in range(first, len(g))])
    y = np.tanh(x * 1.2 * env) * 0.8
    return row["h"], row["m"], row["daypart"], s, lufs(y)[0], float(np.mean(g[first:]))


if __name__ == "__main__":
    idx = json.load(open(os.path.join(D, "index.json")))
    rows = idx["rows"]
    T = {}
    if len(sys.argv) > 2:                   # out-of-sample: frozen targets from another day's follower_sim_<day>.json
        T = json.load(open(sys.argv[2]))["targets_presat_db"]
    for dp in ({r["daypart"] for r in rows} if not T else ()):
        T[dp] = float(np.median([lvl(10 ** (np.array(r["block_db"][-WIN:]) / 10)) for r in rows if r["daypart"] == dp]))
    with Pool(4) as p: res = p.map(one, [(r, T[r["daypart"]], s) for s in STRENGTHS for r in rows])
    out = {}
    for s in STRENGTHS:
        tab = {}
        for h, m, dp, ss, lu, gm in res:
            if ss == s: tab.setdefault(h, {"dp": dp, "v": []})["v"].append(lu)
        hm = {h: np.mean(t["v"]) for h, t in tab.items()}
        inside = np.mean([np.std(t["v"]) for t in tab.values()])
        per_dp = {}
        for h, t in tab.items(): per_dp.setdefault(t["dp"], []).append(hm[h])
        rng = {dp: round(float(np.ptp(v)), 2) for dp, v in per_dp.items()}
        sd = np.mean([np.std(v) for v in per_dp.values()])
        out[s] = {"range_hour_means_by_programme": rng, "mean_sd_hour_means_in_programme": round(float(sd), 2),
                  "mean_sd_inside_hour": round(float(inside), 2), "max_range": max(rng.values()),
                  "programmes_within_1.5": sum(v <= 1.5 for v in rng.values())}
        print("S=%.1f" % s, json.dumps(out[s]), flush=True)
    json.dump({"day": DAY, "targets_presat_db": T, "targets_from": sys.argv[2] if len(sys.argv) > 2 else "same day (in-sample)",
               "results": out}, open(os.path.join(HERE, "out", "follower_sim_%d%s.json" % (DAY, "_oos" if len(sys.argv) > 2 else "")), "w"), indent=1)
