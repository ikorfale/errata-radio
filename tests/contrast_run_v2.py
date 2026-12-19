"""One new Python process per note and arm, in original, treated, repeat order.

Run after freezing contrast_pool_v2.json. Use --dry-run for the separate live-cache
smoke test. With --worktrees DIR, load each capture's clean DIR/<commit> checkout.
In an exported tree without Git, verify the three capture code hashes directly.
"""
import argparse
import hashlib
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

from contrast_pool_v2 import HERE, MANIFEST, again_keys, key, load_pool, out_dir, provenance, sidecar, sources
from masking_gate import dec

ROOT = HERE.parent
FADE = .035


def verify_voice(cache, hour, slots, frozen):
    """Check planned pairs as well as the whole manifest. _origin is metadata."""
    names = {f"{s}.{ext}" for s in slots for ext in ("json", "npy")}
    if frozen is not None:
        hashes = {k: v for k, v in frozen[str(hour)].items() if k != "_origin"}
        if names != hashes.keys():
            raise ValueError(f"{hour}: voice plan/manifest disagree: {sorted(names ^ hashes.keys())}")
    for name in sorted(names):
        path = cache / str(hour) / name
        if not path.is_file():
            raise ValueError(f"Missing voice phrase file: {path}")
        if frozen is not None and hashlib.sha256(path.read_bytes()).hexdigest() != hashes[name]:
            raise ValueError(f"Frozen voice SHA-256 mismatch: {path}")


def preflight(dry, worktrees):
    import scipy

    overrides = [k for k in os.environ if k.startswith(("MASK_", "RADIO_")) and k != "MASK_TAG"]
    if overrides:
        raise ValueError(f"Unset render overrides: {overrides}")
    cache = ROOT / "data" / ("voice_cache" if dry else "voice_frozen")
    frozen = None if dry else json.loads(MANIFEST.read_text())["hours"]
    _, refused = provenance(dry)
    configs = {}
    for path, hours in sources(dry).items():
        if path.name in refused:
            continue
        rec = sidecar(path)
        tree = (worktrees / rec["commit"]).resolve() if worktrees else ROOT
        if not dry and (worktrees or (tree / ".git").exists()):
            def git(*args):
                return subprocess.check_output(["git", *args], cwd=tree, text=True).strip()
            if git("rev-parse", "HEAD") != rec["commit"] or git("status", "--porcelain"):
                raise ValueError(f"{path.name} requires a clean checkout of {rec['commit']} under --worktrees")
        for name in ("synth.py", "voice.py", "tests/masking.py"):
            if hashlib.sha256((tree / name).read_bytes()).hexdigest()[:16] != rec["sha256_16"][name]:
                raise ValueError(f"{tree / name} differs from {path.name} capture")
        if (np.__version__, scipy.__version__) != (rec["numpy"], rec["scipy"]):
            print(f"Warning: {path.name} used NumPy {rec['numpy']}, SciPy {rec['scipy']}. "
                  f"Here: {np.__version__}, {scipy.__version__}. Check 1 still applies.", file=sys.stderr)
        for h in hours:
            slots = rec["voice_slots_planned"][str(h)]
            verify_voice(cache, h, slots, frozen)
            configs[h] = (tree, cache, hours, slots, rec["warm_s"])
    return configs


def fade(sig, start, length):
    """v1 raised cosine. The first zero is exactly start + length."""
    if start < 0:
        raise ValueError("Fade would precede previous note")
    result = sig.copy()
    part = result[:, start:start + length]
    part *= .5 * (1 + np.cos(np.pi * np.arange(part.shape[1]) / length))
    result[:, start + length:] = 0
    return result


def measure(masking, x, t0, at, n, hz, pitches, cf):
    """Broadcast gate from masking.one, retaining the unrounded powers for D.

    The capture has no MASK_EQ override. Use its actual post window, including
    spec's NFFT truncation. The original register also includes the removed pitch.
    """
    f, before = masking.spec(x, t0, at - .16, at - .01)
    reg = (f >= min(pitches) / 2**.25) & (f <= max(pitches) * 2**.25)
    power = float(before[reg].sum())
    if cf:
        return {"row": None, "P_cf": power}
    _, after = masking.spec(x, t0, at + .04, at + min(n / masking.SR, 1.2) * .8)
    rise = np.clip(after - before, 0, None)[reg]
    cents = np.array([masking.cents(p, hz) % 1200 for p in f[reg]])
    band = np.minimum(cents, 1200 - cents) <= 50
    tb, total = float(rise[band].sum()), float(rise.sum())
    found = bool(band[np.argmax(rise)])
    share = round(tb / total, 4) if total else 0.
    amp = round(10 * math.log10((tb + 1e-20) / (power + 1e-20)), 2)
    split = {"rise_w": round(10 * math.log10(tb + 1e-20), 2),
             "pre_w": round(10 * math.log10(power + 1e-20), 2)}
    return {"row": dict(hz=round(hz, 1), found=found, share_w=share, amp_w=amp, split=split),
            "accepted": dec(found, share, amp, 0., -5), "tb": tb}


def job(args):
    p, arm, (tree, cache, hours, slots, warm) = args
    # No synth, voice or masking module has been loaded in this fresh interpreter.
    sys.path[:0] = [str(tree), str(tree / "tests")]
    import synth
    import voice
    import masking

    voice.CACHE = str(cache)
    h, k, j = p["hour"], p["k"], p["j"]
    if voice.phrase_slots(h) != slots or warm != masking.WARM:
        raise ValueError(f"{h}: voice plan or warm-up differs from capture")
    sr = synth.SR
    at0, end, _ = masking.appearances(h)[k]
    mv = synth.movement(h)
    slot = synth.motif_slots(mv, set(slots))[k]
    _, notes = synth.motif_notes(mv, synth.chord_for(mv, slot)[0], k)
    pitches = [synth.midi_hz(m) for m, _, _ in notes]
    times = [at0 + a * (30. / mv["bpm"]) for _, a, _ in notes]
    at, t0 = times[j], at0 - warm
    if j < 1 or round(pitches[j], 1) != p["hz"]:
        raise ValueError(f"Target score mismatch for {key(p)}")
    g = max(0., p["prev_rise"] - p["rise"]) + 1 if arm == "G" else 0.
    result = dict(p, arm=arm, g_db=g)

    class Radio(synth.Radio):
        inside = False
        index = 0

        def _voice(self, hour, i, st, length):
            events = self.voice_events
            super()._voice(hour, i, st, length)
            # synth normally swallows missing/corrupt voice data on live playback.
            # The warm-up can also schedule a phrase from the preceding hour.
            if hour in hours and i in self.vslots[hour] and self.voice_events is events:
                raise ValueError(f"Failed to load voice phrase {hour}/{i} from {voice.CACHE}")

        def _motif(self, hour, mv, i, *args):
            self.inside = hour == h and i == slot
            super()._motif(hour, mv, i, *args)
            self.inside = False

        def _add(self, when, sig):
            # _motif adds exactly one fully voiced, panned stereo signal per note.
            # Leave its scheduling, phase continuation and all random draws intact.
            if self.inside:
                i = self.index
                self.index += 1
                if when != times[i]:
                    raise ValueError(f"Lead scheduling mismatch for {key(p)} at note {i}")
                if i == j - 1:
                    if arm == "CF":
                        return
                    if arm in ("S1", "S2"):
                        # Round the two placements just as Radio._add does, before subtracting.
                        start = round((at - self.t) * sr) - round((when - self.t) * sr)
                        length = round(FADE * sr)
                        if arm == "S2":
                            start -= round(.16 * sr) + length
                        sig = fade(sig, start, length)
                if i == j:
                    if arm == "G":
                        sig = sig * 10 ** (g / 20)
                    self.target_n = sig.shape[1]
                    result["tgt_sha"] = hashlib.sha256(sig.tobytes()).hexdigest()
            super()._add(when, sig)

    radio = Radio(t0)
    blocks = []
    onset = round((at - t0) * sr)
    while radio.t < end + 2.:
        block = radio.render(2.)
        if arm == "CF":
            # The follower needs whole blocks. Retain only pre-onset samples.
            block = block[:, :max(0, onset - len(blocks) * 2 * sr)]
        blocks.append(block)
    if radio.index != len(notes):
        raise ValueError(f"Missing or duplicate lead notes for {key(p)}")
    pcm = np.concatenate(blocks, axis=1)
    mono = pcm.mean(axis=0)
    result.update(measure(masking, mono, t0, at, radio.target_n, pitches[j], pitches, arm == "CF"))
    if arm in ("A0", "A0'"):
        result["pcm_sha"] = hashlib.sha256(pcm.tobytes()).hexdigest()
    pre = None
    if arm in ("A0", "S1"):
        # Immediate 150 ms in stereo, and the exact mono slice used by spec.
        pre = (pcm[:, onset - round(.15 * sr):onset].copy(),
               mono[int((at - .16 - t0) * sr):int((at - .01 - t0) * sr)].copy())
    return result, pre


def diagnostic(i, before, short):
    fields = []
    for name, x, y in zip(("stereo [-150,0) ms", "gate mono [-160,-10) ms"), before, short):
        fields.append(f"{name} max_abs={np.max(np.abs(x-y)):.17g} bit_equal={x.tobytes() == y.tobytes()}")
    print(f"S1 vs A0 {i}: " + "  ".join(fields), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="dryrun_v2 only, using data/voice_cache")
    parser.add_argument("--procs", type=int, default=4)
    parser.add_argument("--worktrees", type=Path, help="directory containing clean <commit> checkouts")
    args = parser.parse_args()
    if args.dry_run and args.worktrees:
        parser.error("--worktrees is for production captures only")
    pool = load_pool(args.dry_run)
    configs = preflight(args.dry_run, args.worktrees)
    repeats = again_keys(pool)
    out = out_dir(args.dry_run) / "contrast_rows_v2.jsonl"
    originals, rows = {}, []
    # Barriers guarantee the treated renders finish before A0' even with multiple workers.
    with mp.get_context("spawn").Pool(args.procs, maxtasksperchild=1) as workers:
        for arms in (("A0",), ("CF", "S1", "S2", "G"), ("A0'",)):
            jobs = [(p, a, configs[p["hour"]]) for p in pool for a in arms if a != "A0'" or key(p) in repeats]
            for row, pre in workers.imap(job, jobs, chunksize=1):
                if row["arm"] == "A0":
                    originals[key(row)] = pre
                elif row["arm"] == "S1":
                    diagnostic(key(row), originals.pop(key(row)), pre)
                rows.append(row)
            print(f"Completed {', '.join(arms)} ({len(jobs)} renders)", flush=True)
    out.write_text("".join(json.dumps(row, allow_nan=False) + "\n" for row in rows))
    print(out)


if __name__ == "__main__":
    main()
