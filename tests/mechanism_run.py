"""Render PREREG_mechanism in fresh capture processes.

From the directory containing data/rev, run
    /usr/bin/python3 -B /path/to/tests/mechanism_run.py --worktrees data/rev
Each clean checkout is named by the full commit in its v2 sidecar. The
worktree parent is relative to the working directory. The pool, voice
and output paths are relative to this script, as in v2.
"""
import argparse
from itertools import product
import json
import math
import multiprocessing as mp
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

from contrast_pool_v2 import HERE, key, load_pool
from contrast_read_v2 import index_rows
from contrast_run_v2 import job as contrast_job, preflight

ROWS = HERE / "out" / "mechanism_rows.jsonl"
PAIRS = tuple(product(("live", "frozen"), ("on", "off")))
CELLS = tuple((e, f, r) for e in ("full", "early") for f, r in PAIRS)


def selected_v2():
    """Only the recorded A0 verdict selects notes. Keep the frozen pool order."""
    pool = load_pool(False)
    with (HERE / "out" / "contrast_rows_v2.jsonl").open() as src:
        by = index_rows(pool, map(json.loads, src))
    notes = [p for p in pool if by[key(p)]["A0"]["accepted"] is False]
    if len(notes) != 10:
        raise ValueError(f"Expected 10 v2 A0 rejections, got {len(notes)}")
    return notes, {key(p): by[key(p)] for p in notes}


def render_job(args):
    p, config, cell, replay = args
    tree = config[0]
    sys.path[:0] = [str(tree), str(tree / "tests")]
    import synth
    from synth import (FOLLOW_CLAMP, FOLLOW_S, FOLLOW_TARGET_DB, FOLLOW_WIN, NOTE, SR,
                       block_energy, chord_for, irfft, manifest, movement, next_fast_len,
                       rain, rfft, rng_for, trim_gain)

    previous, follower, reverb = cell or ("full", "live", "on")
    if (replay is not None) != (follower == "frozen"):
        raise ValueError(f"Wrong follower input for {key(p)} {cell}")
    gains = []

    class MechanismRadio(synth.Radio):
        # Capture synth.py e0652dfa05fdefa5, shared by all four v2 checkouts.
        # Only hooks are the dry bypass and the replay/log of the actual ramp.
        def render(self, secs=2.0):
            n = int(secs * SR)
            self._schedule(self.t + secs + 2)
            mv = movement(int(self.t // 3600))
            if mv["rain"] > 0:
                self._add(self.t, rain(self.t, secs, mv["rain"]))
            out = self.buf[:, :n].copy()
            # Shift only the scheduled audio, leaving the unused buffer untouched.
            remaining = max(0, self.used - n)
            self.buf[:, :remaining] = self.buf[:, n:self.used]
            self.buf[:, remaining:self.used] = 0
            self.used = remaining
            # Crossfade the wind level while the previous movement releases.
            r = rng_for("noise", int(self.t))
            since = self.t - mv["hour"] * 3600
            wind = mv["noise"]
            if since < 30:
                old = movement(mv["hour"] - 1)["noise"]
                wind = old + (wind - old) * np.minimum(1, (since + np.arange(n) / SR) / 30)
            nz = r.standard_normal((2, n)) * wind
            from scipy.signal import lfilter
            nz, state = lfilter([0.02], [1, -0.98], nz, axis=1, zi=self.wind_state[:, None])
            self.wind_state = state[:, 0]
            out += nz
            # reverb (overlap-add with carried tail)
            if reverb == "off":
                self.rev_tail = np.zeros((2, 0))
                mix = 0.55 * out
            else:
                ir = self._ir(mv["rev"])
                length = n + ir.shape[1] - 1
                size = next_fast_len(length, real=True)
                if self.fft_size != size:
                    self.ir_fft = rfft(ir, size)
                    self.fft_size = size
                wet = irfft(rfft(out, size) * self.ir_fft, size)[:, :length]
                if self.rev_tail.shape[1]:
                    k = min(self.rev_tail.shape[1], wet.shape[1])
                    wet[:, :k] += self.rev_tail[:, :k]
                    if self.rev_tail.shape[1] > k:
                        wet = np.concatenate([wet, self.rev_tail[:, k:]], axis=1)
                self.rev_tail = wet[:, n:]
                mix = 0.55 * out + 0.45 * wet[:, :n]
            # Reject wind and droplet DC while retaining the lowest drone.
            pole = math.exp(-math.tau * 14 / SR)
            mix, self.dc_state = lfilter([1, -1], [1, -pole], mix, axis=1, zi=self.dc_state)
            mix = mix * trim_gain(self.t + np.arange(n) / SR)
            if replay is None:
                self.fol_e = (self.fol_e + [block_energy(mix)])[-FOLLOW_WIN:]
                lvl = -0.691 + 10 * math.log10(sum(self.fol_e) / len(self.fol_e) + 1e-12)
                g = float(np.clip(FOLLOW_S * (FOLLOW_TARGET_DB[mv["daypart"]] - lvl), -FOLLOW_CLAMP, FOLLOW_CLAMP))
                g0 = g if self.fol_g is None else self.fol_g
            else:
                g0, g = replay[len(gains)]
            gains.append((g0, g))
            self.fol_g = g
            env = 10 ** (np.linspace(g0, g, n, endpoint=False) / 20)
            mix = np.tanh(mix * 1.2 * env) * 0.8
            # Asymmetric waveforms can regain a small DC bias in tanh.
            pole = math.exp(-math.tau * 3 / SR)
            mix, self.output_dc = lfilter([1, -1], [1, -pole], mix, axis=1, zi=self.output_dc)
            si = int((self.t - mv["hour"] * 3600) // mv["slot"])
            ch = chord_for(mv, si)[1]
            if getattr(self, "_rev_hour", None) != mv["hour"]:
                self._rev_hour, self._rev = mv["hour"], manifest(mv["hour"])[1]
            h0 = mv["hour"] * 3600
            self.now = {"t": self.t, "movement": mv["name"], "key": mv["key"], "chord": [NOTE[m % 12] for m in ch],
                        "slot_seconds": round(mv["slot"], 4), "reverb_seconds": round(mv["rev"], 1),
                        "brightness": round(mv["bright"], 2), "daypart": mv["daypart"], "daypart_title": mv["daypart_title"],
                        "bpm": round(mv["bpm"]), "binaural_beat_hz": round(mv["beat"], 1) if mv["sub"] > 0 else 0,
                        "layers": [k for k in ("sub", "shimmer", "pluck", "pulse", "birds", "rain") if mv[k] > 0] + ["pad", "bells"] + (["wind"] if mv["noise"] > 0 else []),
                        "cover": "/covers/" + mv["daypart"] + ".jpg", "next_movement_utc": (mv["hour"] + 1) * 3600,
                        "movement_started_utc": h0, "elapsed_in_movement": round(self.t - h0, 1),
                        "slot_index": si, "slot_started_utc": round(h0 + si * mv["slot"], 3),
                        "next_slot_utc": round(min(h0 + (si + 1) * mv["slot"], h0 + 3600), 3),
                        "loudness_follower_db": round(self.fol_g, 2), "render_revision": self._rev, "manifest": "/manifest/%d.json" % mv["hour"],
                        "voice": next(({**e[2], "started_utc": round(e[0], 1), "ends_utc": round(e[1], 1)}
                                       for e in self.voice_events if e[0] <= self.t < e[1]), None),
                        "motif": next(({**e[2], "started_utc": round(e[0], 1), "ends_utc": round(e[1], 1)}
                                       for e in self.motif_events if e[0] <= self.t < e[1]), None),
                        "voice_engine": "CHIMERA physical-model voice (MIT)"}
            self.t += secs
            return mix

    # v2's job defines its own scheduling/target subclass of synth.Radio.
    # Supply its base only in this worker, keeping S2 and pre_w exactly as in v2.
    arm = "A0" if previous == "full" else "S2"
    with patch.object(synth, "Radio", MechanismRadio):
        result, _ = contrast_job((p, arm, config))

    row = {k: p[k] for k in ("file", "hour", "k", "j", "hz")}
    row.update(commit=tree.name, run="cell" if cell else "A0",
               pre_w=result["row"]["split"]["pre_w"], tgt_sha=result["tgt_sha"], gains=gains)
    if cell:
        row.update(E=previous, F=follower, R=reverb)
    if arm == "A0":  # v2 hashes the concatenated stereo PCM for full renders.
        row["pcm_sha"] = result["pcm_sha"]
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktrees", type=Path, required=True)
    parser.add_argument("--procs", type=int, choices=range(1, 5), default=4)
    args = parser.parse_args()
    notes, _ = selected_v2()
    configs = preflight(False, args.worktrees)
    recordings = [(p, configs[p["hour"]], None, None) for p in notes]
    with mp.get_context("spawn").Pool(args.procs, maxtasksperchild=1) as workers:
        rows = list(workers.imap(render_job, recordings, chunksize=1))
        print(f"Recorded {len(rows)} A0 trajectories", flush=True)
        trajectories = {key(row): row["gains"] for row in rows}
        jobs = [(p, configs[p["hour"]], cell, trajectories[key(p)] if cell[1] == "frozen" else None)
                for p in notes for cell in CELLS]
        for count, row in enumerate(workers.imap(render_job, jobs, chunksize=1), 1):
            rows.append(row)
            if count % len(CELLS) == 0:
                print(f"Completed {count}/{len(jobs)} cells", flush=True)
    ROWS.write_text("".join(json.dumps(row, allow_nan=False) + "\n" for row in rows))
    print(ROWS)


if __name__ == "__main__":
    main()
