#!/usr/bin/env python3
"""Replay any stretch of errata radio as WAV from its UTC time.
  python3 replay.py 2026-12-10T15:31:10Z 30 out.wav [--revision HEX]
Starts 10 s early on the 2 s block grid (the longest reverb is 8 s), so the PCM equals what the
station rendered at that moment if the render_revision matches (checked by tests/resume.py on one
machine; numpy/scipy/CPU differences can still change the last bit). The mp3 stream itself is not
bit-reproducible: encoder frames depend on when the encoder started."""
import sys, os, wave, json, argparse, datetime as dt, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from synth import Radio, SR, GRID, manifest

ap = argparse.ArgumentParser()
ap.add_argument("at"); ap.add_argument("seconds", type=float); ap.add_argument("out")
ap.add_argument("--revision", help="render_revision from now.json or /manifest/<hour>.json; refuse on mismatch")
a = ap.parse_args()
t = float(a.at) if a.at.replace(".", "").isdigit() else dt.datetime.fromisoformat(a.at.replace("Z", "+00:00")).timestamp()
rev = manifest(int(t // 3600))[1]
if a.revision and a.revision != rev:
    sys.exit("render_revision differs: this code declares %s, you asked for %s (different code or versions)" % (rev, a.revision))
start = (t - 10) // GRID * GRID
r = Radio(start); out = []
while r.t < t + a.seconds:
    out.append(r.render(GRID))
x = np.concatenate(out, axis=1)[:, int(round((t - start) * SR)): int(round((t - start + a.seconds) * SR))]
with wave.open(a.out, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((x.T.clip(-1, 1) * 32767).astype("<i2").tobytes())
print(json.dumps({"out": a.out, "from_utc": t, "seconds": a.seconds, "render_revision": rev}))
