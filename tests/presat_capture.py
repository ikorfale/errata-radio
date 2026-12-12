"""#1027 stage 1: capture the pre-saturator mix so a slow follower can be simulated offline without touching
synth.py (an edit there bumps render_revision). For each hour of a fixed day and minutes 10/30/50: render from
40 s before the minute, record every 2 s block's K-weighted level of the pre-saturator signal (dB, block filtered
from zero state, the same quantity a FIR follower would use), keep the last 10 blocks (20 s) raw as float32, and
the current post-saturator LUFS of those 20 s. Output: data/follower/<day>/h<HH>m<MM>.npz + index.json.
Stage 2 (follower_sim.py, to write): per-daypart targets, apply the follower, compare hour spreads."""
import sys, os, json, types, numpy as np
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
DAY = int(sys.argv[1]) if len(sys.argv) > 1 else 1765324800
MINS = (10, 30, 50)
OUT = os.path.join(ROOT, "data", "follower", str(DAY))


def kfilter_ba(sr):
    """BS.1770 K-weighting (shelf + high-pass) as two biquads for any sample rate (pyloudnorm's formulas)."""
    import math
    G, Q, fc = 3.999843853973347, 0.7071752369554196, 1681.974450955533
    K = math.tan(math.pi * fc / sr); Vh = 10 ** (G / 20); Vb = Vh ** 0.4996667741545416
    a0 = 1 + K / Q + K * K
    b1 = [(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0]
    a1 = [1, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]
    Q2, fc2 = 0.5003270373238773, 38.13547087602444
    K = math.tan(math.pi * fc2 / sr); a0 = 1 + K / Q2 + K * K
    b2 = [1, -2, 1]; a2 = [1, 2 * (K * K - 1) / a0, (1 - K / Q2 + K * K) / a0]
    return (b1, a1), (b2, a2)


def klevel(x, sr):
    from scipy.signal import lfilter
    (b1, a1), (b2, a2) = kfilter_ba(sr)
    y = lfilter(b2, a2, lfilter(b1, a1, x, axis=1), axis=1)
    return float(-0.691 + 10 * np.log10((y ** 2).mean(axis=1).sum() + 1e-12))


def one(job):
    import synth
    from calib_lufs import lufs
    cap = []
    class Proxy(types.ModuleType):
        def __getattr__(self, k): return getattr(np, k)
    proxy = Proxy("np_proxy")
    proxy.tanh = lambda v: (cap.append(np.array(v, dtype=np.float64) / 1.2), np.tanh(v))[1]
    synth.np = proxy                        # only synth.render's saturator calls np.tanh
    h, m = job; t1 = DAY + h * 3600 + m * 60
    r = synth.Radio(t1 - 40)
    post = [r.render(2.0) for _ in range(20)]
    lv = [klevel(c, synth.SR) for c in cap]
    raw = np.concatenate(cap[-10:], axis=1).astype(np.float32)
    lu = lufs(np.concatenate(post[-10:], axis=1))[0]
    np.savez_compressed(os.path.join(OUT, "h%02dm%02d.npz" % (h, m)), presat=raw)
    return dict(h=h, m=m, block_db=lv, lufs_now=lu, daypart=synth.movement(int(t1 // 3600))["daypart"])


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    with Pool(4) as p: res = p.map(one, [(h, m) for h in range(24) for m in MINS])
    json.dump({"day": DAY, "mins": MINS, "sr_note": "presat = mix*trim before *1.2 and tanh; block 2 s", "rows": res},
              open(os.path.join(OUT, "index.json"), "w"))
    for r in res: print(r["h"], r["m"], r["daypart"], round(r["lufs_now"], 2), round(float(np.mean(r["block_db"][-15:])), 2))
