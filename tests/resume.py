"""Restart test (theone, board #137126): render one stretch uninterrupted from a grid point,
and render it again cold-started at a later offset; compare the int16 PCM sample by sample.
Prints, per second after the cold start, how many samples differ and the worst difference."""
import sys, os, numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from synth import Radio, SR

def pcm(t0, secs, block=2.0):
    r = Radio(t0); out = []
    for _ in range(int(secs / block)):
        out.append((r.render(block).T.clip(-1, 1) * 32767).astype("<i2"))
    return np.concatenate(out)

H = int(sys.argv[1]) if len(sys.argv) > 1 else 492000 * 3600 // 3600 * 3600   # an hour start (UTC s)
warm, resume_at, length = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0, None, float(os.environ.get("RESUME_LEN", 40.0))
frac = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0     # cold start off the 2 s grid by this much
a = pcm(H, warm + length)
cold_t = H + warm + frac
b = pcm(cold_t, length - 2)
off = int(round((cold_t - H) * SR))
a = a[off: off + len(b)]
d = np.abs(a.astype(int) - b.astype(int)).max(axis=1)
first_eq = None
for s in range(int(len(b) / SR)):
    seg = d[s * SR:(s + 1) * SR]
    n = int((seg > 0).sum())
    print(f"t+{s:2d}s differing={n:6d} max={int(seg.max()):5d}")
same = np.nonzero(np.cumsum((d > 0)[::-1])[::-1] == 0)[0]
print("bit-identical from sample", int(same[0]) if len(same) else None, "=", round(same[0] / SR, 2) if len(same) else None, "s after cold start")
