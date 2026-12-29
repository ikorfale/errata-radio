"""Old sound against warm sound around one tune in every programme: loudness before the follower, tone, stereo, and how far
the tune stands out of the bed (500-3000 Hz, same render with the tune muted, loudest 4 s). Old rows are cached in out/.
/usr/bin/python3 tests/warm_levels.py [HOUR0]: 3 jobs at once, under a minute once the old rows exist."""
import json, os, sys
from multiprocessing import get_context
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
H0 = int(sys.argv[1]) if len(sys.argv) > 1 else 499608                  # 30 Dec 2026, 00 UTC
CACHE = os.path.join(ROOT, "tests", "out", "warm_old_%d.json" % H0)
def job(a):
    kind, d = a; os.environ["RADIO_WARM_FROM"] = "0" if kind == "warm" else "9999999"
    import math, numpy as np, synth
    if kind == 'warm':
        import warm, functools
        warm.pad = functools.lru_cache(maxsize=8)(warm.pad)     # the muted render uses the same pads
    hour = H0 + 3 * d + 1; mv = synth.movement(hour); vs = set(synth.voice.phrase_slots(hour))
    ms = synth.motif_slots(mv, vs); i = ms[4]; st = hour * 3600 + i * mv["slot"]
    t0 = int(st // 2 * 2) - 12; res = []
    for mute in (0, 1):
        r = synth.Radio(t0, skip_voice=[(hour, k) for k in vs]); r.keep_pre = True
        if mute: r._motif = lambda *k: None
        p, o = [], []
        for k in range(15):
            x = r.render(2.0)
            if k >= 6: p.append(r.pre_follower); o.append(x)
        res.append((np.concatenate(p, 1), np.concatenate(o, 1)))
    (p, x), (q, _) = res; l = lambda y: -0.691 + 10 * math.log10(synth.block_energy(y) + 1e-12)
    f = np.fft.rfftfreq(4 * synth.SR, 1 / synth.SR); band = (f > 500) & (f < 3000)
    e = lambda y: [float((abs(np.fft.rfft(y[:, k:k + 4 * synth.SR])[:, band]) ** 2).sum()) for k in range(0, y.shape[1] - 4 * synth.SR + 1, 2 * synth.SR)]
    tune = max(10 * math.log10(a / b + 1e-9) for a, b in zip(e(p - q), e(q)))
    S = abs(np.fft.rfft(x.mean(0))) ** 2; F = np.fft.rfftfreq(x.shape[1], 1 / synth.SR)
    b = lambda lo, hi: round(float(10 * np.log10(S[(F >= lo) & (F < hi)].sum() / S.sum() + 1e-12)), 1)
    return a, dict(dp=mv["daypart"], pre=round(l(p), 1), out=round(l(x), 1), peak=round(float(abs(x).max()), 2), low=b(20, 120), mid=b(120, 600),
                   high=b(600, 2500), air=b(2500, 9000), corr=round(float(np.corrcoef(x)[0, 1]), 2), tune=round(tune, 1), nan=bool(np.isnan(x).any()))
if __name__ == "__main__":
    old = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    jobs = [("old", d) for d in range(8)] if not old else [("warm", d) for d in range(8)]
    os.environ["OPENBLAS_NUM_THREADS"] = "1"; W = {}; os.nice(10)
    with get_context("spawn").Pool(4, maxtasksperchild=1) as p:
        for (k, d), z in p.imap_unordered(job, jobs, chunksize=1):
            (old if k == "old" else W)[str(d)] = z
    json.dump(old, open(CACHE, "w"))
    if not W:
        sys.exit("old rows cached, run again for the warm ones")
    for d in "01234567":
        print("%-12s" % W[d]["dp"], " | ".join("%s %s>%s" % (k, old[d][k], W[d][k]) for k in W[d] if k != "dp"))
    print("add to WARM_TRIM_DB:", {W[d]["dp"]: round(old[d]["pre"] - W[d]["pre"], 1) for d in W})
