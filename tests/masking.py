"""Is the hour's motif buried in the mix? An offline lower-bound check, no listeners (markedet, theone; board 13.12).

For each motif appearance: render the same window twice from one clock time, once as broadcast and once with the
motif muted at the mix input (lead() returns zeros; every other random draw is unchanged, which is checked by
comparing the two renders outside the motif). Then, per note:
  mbr_db   motif-to-bed ratio in the best of three bands (fundamental and the first two partials, each +-1/2 ERB),
           where motif = broadcast - muted (so reverb, follower and tanh are included) and bed = muted;
  found    the strongest spectral rise at the note's onset (note window minus the 150 ms before it) inside the motif's
           register of the broadcast mix has the note's pitch class (+-50 cent);
  false    the same test on the muted render (what a peak picker 'finds' with no motif there).
A note the score-guided peak picker cannot pull out is a weak candidate for a casual ear. These numbers flag hours
to fix; they do not show that anyone hears the tune.
usage: masking.py DAY_EPOCH [hours, e.g. 0-23 or 1-22/3] [appearances per hour, default 9] [procs]"""
import sys, os, json, math, numpy as np
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import synth
from synth import Radio, SR, movement

WARM = 40.0      # cold-start resume converges in ~38 s (tests/coldstart.py)
NFFT = 8192
_orig_lead = synth.lead
# offline candidate gains without touching the live stream: MASK_GAIN="dawn=0.21,night=0.18"
for _kv in filter(None, os.environ.get("MASK_GAIN", "").split(",")):
    _k, _v = _kv.split("=")
    synth.MOTIF_GAIN[_k] = float(_v)


# 14.12 (#1078): per-layer mute, to find which layer competes with the motif: MASK_MUTE="pad_voice,bell".
# The muted layer still makes its random draws (its function runs, the output is zeroed), so nothing else shifts.
def _muted(fn):
    def z(*a, **k):
        return fn(*a, **k) * 0
    return z
for _nm in filter(None, os.environ.get("MASK_MUTE", "").split(",")):
    assert _nm in ("pad_voice", "bell", "pluck", "kick", "bird"), _nm
    setattr(synth, _nm, _muted(getattr(synth, _nm)))


def appearances(hour):
    """(at0, end, meta) of every motif appearance in the hour, computed as _motif() does (no rendering)."""
    import voice
    mv = movement(hour)
    L, beat = mv["slot"], 60.0 / mv["bpm"]
    out = []
    ms = synth.motif_slots(mv, set(voice.phrase_slots(hour)))
    for i in ms:
        st = hour * 3600 + i * L
        deg = synth.chord_for(mv, i)[0]
        var, notes = synth.motif_notes(mv, deg, ms.index(i))
        at0 = st + beat
        out.append((at0, at0 + sum(l for _, _, l in notes) * beat / 2, {"variation": var}))
    return out


def render(at0, end, mute):
    notes = []
    pend = []

    def lead(hz, n, rr, *a):     # *a: ph0, t0 since the repeat phase fix (f49abfc)
        s = _orig_lead(hz, n, rr, *a)
        pend.append((hz, n))
        return s * 0 if mute else s

    class R(Radio):
        def _add(self, at, sig):
            if pend:
                hz, n = pend.pop()
                notes.append((at, hz, n))
            return Radio._add(self, at, sig)

    synth.lead = lead
    try:
        t0 = at0 - WARM
        r = R(t0)
        blocks = []
        while r.t < end + 2.0:
            blocks.append(r.render(2.0))
    finally:
        synth.lead = _orig_lead
    x = np.concatenate(blocks, axis=1).mean(axis=0)
    return t0, x, [nn for nn in notes if at0 - 0.01 <= nn[0] < end + 0.01]


def erb(f):
    return 24.7 * (4.37 * f / 1000 + 1)


def spec(x, t0, a, b):
    i, j = int((a - t0) * SR), int((b - t0) * SR)
    seg = x[max(i, 0):j]
    if len(seg) > NFFT:
        seg = seg[:NFFT]
    if len(seg) < 1024:
        return None, None
    w = np.hanning(len(seg))
    S = np.abs(np.fft.rfft(seg * w, n=NFFT)) ** 2 / (w ** 2).sum()     # power density, comparable across lengths
    f = np.fft.rfftfreq(NFFT, 1 / SR)
    return f, S


def cents(a, b):
    return 1200 * math.log2(a / b)


def one(args):
    hour, k, at0, end, meta = args
    t0, xw, notes = render(at0, end, False)
    _, xm, _ = render(at0, end, True)
    d = xw - xm
    pre = int((WARM - 1.0) * SR)            # before the motif starts: the two renders must agree
    bed_diff = float(np.abs(d[:pre]).max())
    his = [hz for _, hz, _ in notes]
    lo, hi = min(his) / 2 ** (3 / 12), max(his) * 2 ** (3 / 12)
    rows = []; rows_hz = []
    onsets = sorted(x[0] for x in notes)
    for at, hz, n in notes:
        a, b = at + 0.04, at + min(n / SR, 1.2) * 0.8
        # 13.12: the lead rings 0.6 s past its slot, so at 80 bpm a 0.74 s window spans the next one or two onsets and the
        # 'strongest rise' was often the neighbour (solo check, hour 10). MASK_IOI=1 ends the window at the next onset.
        if os.environ.get("MASK_IOI") == "1":
            nxt = [o for o in onsets if o > at + 0.01]
            if nxt:
                b = min(b, nxt[0] - 0.005)
        f, Sw = spec(xw, t0, a, b)
        if f is None:
            continue
        _, Sm = spec(xm, t0, a, b)
        _, Sd = spec(d, t0, a, b)
        best = -99
        for h in (1, 2, 3):
            fc = hz * h
            m = (f > fc - erb(fc) / 2) & (f < fc + erb(fc) / 2)
            r = 10 * math.log10((Sd[m].sum() + 1e-20) / (Sm[m].sum() + 1e-20))
            best = max(best, r)
        reg = (f >= lo) & (f <= hi)

        _, Pw = spec(xw, t0, at - 0.16, at - 0.01)
        if os.environ.get("MASK_EQ") == "1":
            # 13.12: the onset window (up to 0.9 s) was longer than the 0.15 s 'before' window, and a steady tone's peak
            # power density grows with window length, so a note still ringing from before 'rose' by ~3 dB on length alone
            # and won the argmax (hour 10: the peak rise was always the previous pitch). Equal 0.15 s windows on both sides.
            _, Sw = spec(xw, t0, at + 0.01, at + 0.16); _, Sm = spec(xm, t0, at + 0.01, at + 0.16); _, Sd = spec(d, t0, at + 0.01, at + 0.16)
        _, Pm = spec(xm, t0, at - 0.16, at - 0.01)

        def hit(S, P):
            # onset-gated: what rose at this note's onset, so the previous note's own tail does not count
            S = np.clip(S - P, 0, None) if P is not None else S
            pk = f[reg][np.argmax(S[reg])]
            c = cents(pk, hz) % 1200
            return min(c, 1200 - c) <= 50     # pitch class, any octave inside the register
        # bed onset activity at this note (markedet, #138471): positive spectral flux of the muted render inside the
        # register, relative to the bed's level there just before; high = the bed itself starts notes here
        flux = None
        if Pm is not None:
            rise = np.clip(Sm[reg] - Pm[reg], 0, None).sum()
            flux = round(10 * math.log10((rise + 1e-20) / (Pm[reg].sum() + 1e-20)), 1)
        # solo ceiling (markedet #138496): the same picker on the motif alone (broadcast - muted). A note missed here too
        # is missed for a reason inside the note (repeat, legato, soft attack), not the mix. solo_rise_db: the motif's own
        # onset rise in its register; repeat: same pitch as the previous note (theone #138501: must still show an attack)
        _, Pd = spec(d, t0, at - 0.16, at - 0.01)
        solo_rise = None
        if Pd is not None:
            solo_rise = round(10 * math.log10((np.clip(Sd[reg] - Pd[reg], 0, None).sum() + 1e-20) / (Pd[reg].sum() + 1e-20)), 1)
        # gate scores (nadir-codex #138572/#138580, theone #138571/#138577), defined the same way on broadcast and muted:
        # R = positive rise at the onset (after - before, equal 0.15 s windows); share = R inside the note's pitch-class
        # band (all octaves in the register, +-50 cents) / R over the whole register; amp_db = R inside that band relative
        # to the register's level just before the onset. A gate needs both: share alone is 1 for a near-zero residue.
        def gate(S, P):
            if P is None:
                return None, None
            Rr = np.clip(S - P, 0, None)
            fr = f[reg]
            c = np.array([cents(x, hz) % 1200 if x > 0 else 600 for x in fr])
            band = np.minimum(c, 1200 - c) <= 50
            tot, tb = Rr[reg].sum(), Rr[reg][band].sum()
            share = float(tb / tot) if tot > 0 else 0.0
            amp = 10 * math.log10((tb + 1e-20) / (P[reg].sum() + 1e-20))
            return round(share, 4), round(amp, 2)

        def db(v):
            return round(10 * math.log10(v + 1e-20), 2)

        def band_rise(S, P):
            # the two terms of amp_db (markedet #139316): in-band positive rise after onset, and register level before
            fr = f[reg]
            c = np.array([cents(x, hz) % 1200 if x > 0 else 600 for x in fr])
            band = np.minimum(c, 1200 - c) <= 50
            return float(np.clip(S - P, 0, None)[reg][band].sum()), float(P[reg].sum())
        split = None
        if Pw is not None and Pm is not None and Pd is not None:
            rw, bw = band_rise(Sw, Pw); rm, bm = band_rise(Sm, Pm); rd, bd = band_rise(Sd, Pd)
            # rise_* = numerator, pre_* = denominator; w = broadcast, m = bed alone, d = motif alone (incl. previous
            # notes' tails). pre_w vs pre_m + pre_d shows the cross-term, so no dB is subtracted to assign a cause.
            split = {"rise_w": db(rw), "rise_m": db(rm), "rise_d": db(rd), "pre_w": db(bw), "pre_m": db(bm),
                     "pre_d": db(bd), "pre_sum": db(bm + bd)}
        g_w, g_m = gate(Sw, Pw), gate(Sm, Pm)
        rep = bool(rows_hz and abs(cents(hz, rows_hz[-1])) < 50)
        rows_hz.append(hz)
        rows.append({"hz": round(hz, 1), "mbr_db": round(best, 1), "found": hit(Sw, Pw), "false": hit(Sm, Pm),
                     "bed_flux_db": flux, "solo_found": hit(Sd, Pd), "solo_rise_db": solo_rise, "repeat": rep,
                     "share_w": g_w[0], "amp_w": g_w[1], "share_m": g_m[0], "amp_m": g_m[1], "split": split})
    mv = movement(hour)
    return {"hour": hour, "k": k, "at0": round(at0, 2), "daypart": mv["daypart"], "movement": mv["name"],
            "variation": meta["variation"], "bed_diff_before": bed_diff, "notes": rows}


def provenance(out, hours):
    """16.12: the 15.12 capture could not be re-rendered (every note off by 0.4-1.8 dB at the same commit, same
    numpy/scipy, no voice then or now, not the old MASK_GAIN), so its state is lost. Every run now writes
    <out>.prov.json: commit, uncommitted changes to the files that shape the sound, MASK_* env, the code hashes
    actually loaded, library versions, and which voice phrases of the rendered hours were in the cache."""
    import subprocess, hashlib, scipy
    import voice
    root = os.path.dirname(os.path.abspath(synth.__file__))
    git = lambda *a: subprocess.run(["git", *a], cwd=root, capture_output=True, text=True).stdout.strip()
    sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]
    files = ["synth.py", "voice.py", "tests/masking.py"]
    cached = {str(h): [s for s in voice.phrase_slots(h) if os.path.exists(voice.cache_path(h, s))] for h in hours}
    rec = {"written_utc": __import__("time").time(), "commit": git("rev-parse", "HEAD"),
           "dirty": git("status", "--porcelain", "--", *files).splitlines(),
           "env": {k: v for k, v in os.environ.items() if k.startswith(("MASK_", "RADIO_"))},
           "sha256_16": {f: sha(os.path.join(root, f)) for f in files},
           "numpy": np.__version__, "scipy": scipy.__version__, "warm_s": WARM,
           "voice_cache": voice.CACHE, "voice_slots_cached": cached,
           "voice_slots_planned": {str(h): voice.phrase_slots(h) for h in hours}}
    json.dump(rec, open(out + ".prov.json", "w"), indent=1)
    if rec["dirty"]:
        print("WARNING: uncommitted changes in", rec["dirty"], "- this run cannot be re-rendered from a commit", flush=True)


def main():
    day = int(sys.argv[1])
    hs = sys.argv[2] if len(sys.argv) > 2 else "0-23"
    hs, step = (hs.split("/") + ["1"])[:2]
    a, b = (map(int, hs.split("-")) if "-" in hs else (int(hs), int(hs)))
    per = int(sys.argv[3]) if len(sys.argv) > 3 else 9
    procs = int(sys.argv[4]) if len(sys.argv) > 4 else 4
    jobs = []
    for h in range(a, b + 1, int(step)):
        hour = day // 3600 + h
        for k, (at0, end, meta) in enumerate(appearances(hour)[:per]):
            jobs.append((hour, k, at0, end, meta))
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "masking-%d%s.jsonl" % (day, os.environ.get("MASK_TAG", "")))
    provenance(out, sorted({j[0] for j in jobs}))
    with Pool(procs) as p, open(out, "a") as fo:
        for res in p.imap_unordered(one, jobs):
            fo.write(json.dumps(res) + "\n"); fo.flush()
            ns = res["notes"]
            print(res["hour"] % 24, res["k"], res["variation"], "found %d/%d false %d mbr_med %.1f bed_diff %.2g" % (
                sum(x["found"] for x in ns), len(ns), sum(x["false"] for x in ns),
                float(np.median([x["mbr_db"] for x in ns])) if ns else float("nan"), res["bed_diff_before"]), flush=True)


if __name__ == "__main__":
    main()
