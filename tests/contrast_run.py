"""Designed level contrast, the render (tests/PREREG_contrast.md, pool tests/out/contrast_pool.json).
For every pool note (hour, k, j) and each arm release x gain, re-render the appearance with the synth of the capture
(run from a worktree of a9bc477: python3 <main>/tests/contrast_run.py <worktree> [procs]) and keep row j:
  release orig | short: the previous lead note (j-1) is multiplied by a raised-cosine fade to 0 over 35 ms starting
                        at the target's onset; nothing else is touched;
  gain    orig | raised: the target note (j) is multiplied by 10^(g/20), g = max(0, prev rise_w - target rise_w) + 1 dB
                        from the captured row.
The arms act inside Radio._add on the final lead-note signal, so the muted render (motif zeroed) is identical across
arms. Check 2 (target unchanged by the release knob) is run as bit-identity of the target's own added signal across
release arms (sha256), which is stricter than the -60 dB solo bound in the prereg.
Output: tests/out/contrast_rows.jsonl (one line per note x arm)."""
import sys, os, json, hashlib, math
import numpy as np
from multiprocessing import Pool
W = os.path.abspath(sys.argv[1])
sys.path.insert(0, W); sys.path.insert(0, os.path.join(W, "tests"))
import synth, voice, masking
from synth import Radio, SR, movement
MAIN = os.path.dirname(os.path.abspath(__file__))
FADE = 0.035
ARM = {}


def times(hour, k):
    mv = movement(hour); L, beat = mv["slot"], 60.0 / mv["bpm"]; e8 = beat / 2
    ms = synth.motif_slots(mv, set(voice.phrase_slots(hour)))
    i = ms[k]
    var, notes = synth.motif_notes(mv, synth.chord_for(mv, i)[0], k)
    at0 = hour * 3600 + i * L + beat
    return [at0 + a * e8 for _, a, _ in notes]


def render(at0, end, mute):
    notes, pend = [], []
    orig_lead = masking._orig_lead

    def lead(hz, n, rr, *a):
        s = orig_lead(hz, n, rr, *a)
        pend.append((hz, n))
        return s * 0 if mute else s

    tp, tt = ARM["t_prev"], ARM["t_tgt"]

    class R(Radio):
        def _add(self, at, sig):
            if pend:
                hz, n = pend.pop()
                notes.append((at, hz, n))
                if ARM["short"] and abs(at - tp) < 1e-3:
                    i0 = int(round((tt - tp) * SR)); nf = int(round(FADE * SR))
                    w = np.ones(sig.shape[-1])
                    seg = w[i0:i0 + nf]
                    seg[:] = 0.5 * (1 + np.cos(np.pi * np.arange(len(seg)) / nf))
                    w[i0 + nf:] = 0.0
                    sig = sig * w
                    ARM["hit_prev"] += 1; ARM["rang"] = i0 < sig.shape[-1]
                if abs(at - tt) < 1e-3:
                    sig = sig * 10 ** (ARM["g_db"] / 20)
                    if not mute:
                        ARM["tgt_sha"] = hashlib.sha256(np.ascontiguousarray(sig).tobytes()).hexdigest()[:16]
                    ARM["hit_tgt"] += 1
            return Radio._add(self, at, sig)

    synth.lead = lead
    try:
        t0 = at0 - masking.WARM
        r = R(t0); blocks = []
        while r.t < end + 2.0:
            blocks.append(r.render(2.0))
    finally:
        synth.lead = orig_lead
    x = np.concatenate(blocks, axis=1).mean(axis=0)
    return t0, x, [nn for nn in notes if at0 - 0.01 <= nn[0] < end + 0.01]


def job(a):
    p, short, raised = a
    ts = times(p["hour"], p["k"]); j = p["j"]
    g = max(0.0, p["prev_rise"] - p["rise"]) + 1.0 if raised else 0.0
    ARM.clear(); ARM.update(short=short, g_db=g, t_prev=ts[j - 1], t_tgt=ts[j], hit_prev=0, hit_tgt=0, tgt_sha=None, rang=None)
    masking.render = render
    at0, end, meta = masking.appearances(p["hour"])[p["k"]]
    res = masking.one((p["hour"], p["k"], at0, end, meta))
    n = res["notes"][j] if j < len(res["notes"]) else None
    return {"file": p["file"], "hour": p["hour"], "k": p["k"], "j": j, "release": "short" if short else "orig",
            "gain": "raised" if raised else "orig", "g_db": round(g, 2), "hit_prev": ARM["hit_prev"],
            "hit_tgt": ARM["hit_tgt"], "prev_rang": ARM["rang"], "tgt_sha": ARM["tgt_sha"], "row": n,
            "cap": {"prev_rise": p["prev_rise"], "rise": p["rise"], "pre_d": p["pre_d"], "base_acc": p["base_acc"]}}


if __name__ == "__main__":
    pool = json.load(open(os.path.join(MAIN, "out", "contrast_pool.json")))
    procs = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    jobs = [(p, s, g) for p in pool for s in (False, True) for g in (False, True)]
    if os.environ.get("CONTRAST_ONLY"):
        jobs = jobs[:int(os.environ["CONTRAST_ONLY"])]
    out = os.path.join(MAIN, "out", os.environ.get("CONTRAST_OUT", "contrast_rows.jsonl"))
    open(out, "w").close()
    with Pool(procs) as P, open(out, "a") as fo:
        for r in P.imap_unordered(job, jobs):
            fo.write(json.dumps(r) + "\n"); fo.flush()
            print(r["hour"] % 24, r["k"], r["j"], r["release"], r["gain"], "prev_hit", r["hit_prev"], "tgt_hit",
                  r["hit_tgt"], "found", r["row"] and r["row"]["found"], flush=True)
