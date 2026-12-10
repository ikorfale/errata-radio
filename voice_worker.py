#!/usr/bin/env python3
"""Renders Longwave's sung phrases ahead of time: for the current and next UTC hour, every phrase
voice.plan() asks for is sung by the CHIMERA CLI (lead, plus a harmony voice when planned), resampled
to the station rate, panned, and stored as voice_cache/<hour>/<slot>.npy (+ .json with the lyrics).
Old hours are deleted. Runs as its own user service so a slow render never stalls the stream."""
import json, os, shutil, subprocess, sys, tempfile, time
import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import voice
from synth import SR

CHIMERA = os.environ.get("CHIMERA_BIN", os.path.expanduser("~/work/lab/chimera-engine/target/release/chimera"))
_syl = {}


def nsyl(text):
    if text not in _syl:
        out = subprocess.run([CHIMERA, "syllables", text], capture_output=True, text=True, timeout=30, check=True).stdout
        _syl[text] = len(json.loads(out))
    return _syl[text]


def sing(body, midi, beats, lyrics, bpm, tmp):
    j = {"bpm": bpm, "t0": 0.2, "vibrato": 30, "notes": [[m, b] for m, b in zip(midi, beats)], "lyrics": lyrics}
    jf = os.path.join(tmp, "in.json")
    json.dump(j, open(jf, "w"))
    subprocess.run([CHIMERA, "render", "notes", jf, os.path.join(tmp, "out"), body, "--float"],
                   capture_output=True, text=True, timeout=240, check=True)
    sr, x = wavfile.read(os.path.join(tmp, "out.wav"))
    x = x.astype(np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if not np.isfinite(x).all():
        raise RuntimeError("non-finite samples")
    x = resample_poly(x, SR, sr) if sr != SR else x
    pk = np.abs(x).max()
    return x / pk if pk > 1e-6 else x


RELEASE = 0.9   # seconds of fade at the end of a phrase (CHIMERA stops phonation dead at the last note's end)


def held(beats, bpm):
    """Last note held longer so the release fade eats the extension instead of the sung note."""
    return list(beats[:-1]) + [beats[-1] + RELEASE * bpm / 60]


def release(x):
    """Raised-cosine fade over RELEASE seconds ending where the voice actually falls silent."""
    env = np.abs(x).max(axis=0)
    loud = np.nonzero(env > 0.01 * env.max())[0]
    end = int(loud[-1]) + 1 if len(loud) else x.shape[1]
    f = min(int(RELEASE * SR), end // 2)
    x = x[:, :end + int(0.05 * SR)].copy()
    x[:, end - f:end] *= 0.5 * (1 + np.cos(np.linspace(0, np.pi, f)))
    x[:, end:] = 0
    return x


def render(hour, slot):
    p = voice.plan(hour, slot, nsyl)
    beats = held(p["beats"], p["bpm"])
    with tempfile.TemporaryDirectory() as tmp:
        lead = sing(p["body"], p["midi"], beats, p["lyrics"], p["bpm"], tmp)
        L, R = lead * (1 - p["pan"]) / 2, lead * (1 + p["pan"]) / 2
        if p["harmony"]:
            h = sing(p["harmony"]["body"], p["harmony"]["midi"], beats, p["lyrics"], p["bpm"], tmp) * 0.6
            n = max(len(lead), len(h))
            L, R, h = (np.pad(a, (0, n - len(a))) for a in (L, R, h))
            L, R = L + h * (1 + p["pan"]) / 2, R + h * (1 - p["pan"]) / 2
    x = np.stack([L, R]).astype(np.float32)
    # soft onset, long natural release
    f = int(0.02 * SR)
    x[:, :f] *= np.linspace(0, 1, f)
    x = release(x)
    d = os.path.dirname(voice.cache_path(hour, slot))
    os.makedirs(d, exist_ok=True)
    np.save(voice.cache_path(hour, slot) + ".tmp.npy", x)
    os.replace(voice.cache_path(hour, slot) + ".tmp.npy", voice.cache_path(hour, slot))
    p["seconds"] = round(x.shape[1] / SR, 2)
    json.dump(p, open(voice.meta_path(hour, slot), "w"))
    return p


def main(once=False):
    while True:
        now_h = int(time.time() // 3600)
        work = 0
        for hour in (now_h, now_h + 1):
            for slot in voice.phrase_slots(hour):
                if os.path.exists(voice.cache_path(hour, slot)):
                    continue
                if hour == now_h and hour * 3600 + (slot + 1) * voice.movement(hour)["slot"] < time.time():
                    continue                      # already past
                try:
                    p = render(hour, slot)
                    print("sang", hour, slot, p["body"], repr(p["lyrics"]), p["seconds"], "s", flush=True)
                except Exception as e:
                    print("fail", hour, slot, repr(e)[:300], flush=True)
                work += 1
        if os.path.isdir(voice.CACHE):
            for name in os.listdir(voice.CACHE):
                if name.isdigit() and int(name) < now_h - 1:
                    shutil.rmtree(os.path.join(voice.CACHE, name), ignore_errors=True)
        if once:
            return
        if not work:
            time.sleep(60)


if __name__ == "__main__":
    main(once="--once" in sys.argv)
