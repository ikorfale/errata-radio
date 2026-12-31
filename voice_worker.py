#!/usr/bin/env python3
"""Renders Longwave's sung phrases ahead of time: for the current and next UTC hour, every phrase
voice.plan() asks for is sung by the CHIMERA CLI (lead, plus a harmony voice when planned), resampled
to the station rate, panned, and stored as voice_cache/<hour>/<slot>.npy (+ .json with the lyrics).
Old hours are deleted. Runs as its own user service so a slow render never stalls the stream."""
import json, os, re, shutil, subprocess, sys, tempfile, time
import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import voice
from synth import SR

KEEP_HOURS = 50                      # past hours kept: designed-contrast renders re-read captured hours (PREREG_contrast_v2)
CHIMERA = os.environ.get("CHIMERA_BIN", os.path.expanduser("~/work/lab/chimera-engine/target/release/chimera"))
_syl = {}


def engine_id():
    """Which CHIMERA sang: git commit of the checkout and sha256 of the binary. Phrase json files stay as they are
    (old bit-for-bit controls compare them); this goes to engine.meta beside them, once per hour directory."""
    import hashlib
    try:
        h = hashlib.sha256(open(CHIMERA, "rb").read()).hexdigest()
    except OSError:
        h = None
    src = os.path.dirname(os.path.dirname(os.path.dirname(CHIMERA)))
    r = subprocess.run(["git", "-C", src, "rev-parse", "HEAD"], capture_output=True, text=True)
    return {"bin": CHIMERA, "bin_sha256": h, "commit": r.stdout.strip() or None}


ENGINE = None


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


OA = os.path.expanduser("~/work/tools/oa")
MAX_WER = 0.5    # a worded phrase the recogniser cannot follow is sung as a vocalise instead


def heard(x, tmp):
    """What a speech recogniser hears in the solo lead (tools/oa hear). '' if it is unavailable."""
    wav, mp3 = os.path.join(tmp, "asr.wav"), os.path.join(tmp, "asr.mp3")
    wavfile.write(wav, SR, (x / (np.abs(x).max() + 1e-9) * 0.9 * 32767).astype(np.int16))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", wav, mp3], check=True, timeout=60)
    out = subprocess.run([OA, "hear", mp3], capture_output=True, text=True, timeout=120)
    lines = out.stdout.strip().splitlines()
    return lines[-1].strip() if out.returncode == 0 and lines else None


def wer(ref, hyp):
    norm = lambda t: re.findall(r"[a-z]+", t.lower().replace("harbor", "harbour"))
    a, b = norm(ref), norm(hyp)
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j-1] + 1, prev + (a[i-1] != b[j-1]))
    return d[-1] / max(len(a), 1)


def gate(p, lead, tmp):
    """Words only if they survive: CHIMERA's English is often unintelligible (tests/intelligibility.py,
    2026-12-12: 6 of 24 sung lines understood; the line decides, not the voice). The recogniser is stable on the
    same audio (24/24 same verdict on a second pass), so the verdict is recorded and the phrase falls back
    to a vocalise on the same notes. Fails closed since 2026-12-31 (recogniser out of credit): unheard words are
    more likely garbled than not, so without a verdict the phrase is a vocalise too."""
    h = heard(lead, tmp)
    if h is None:
        w, bad = None, True
    else:
        w = round(wer(p["lyrics"], h), 2)
        bad = w > MAX_WER
    p["asr"] = {"heard": h, "wer": w, "fallback": bad}
    if bad:
        p["sung_as_written"] = p["lyrics"]
        v = ["ah", "oh", "ooh", "ay", "ee", "oo"][(p["hour"] * 1000 + p["slot"]) % 6]
        p["lyrics"] = " ".join([v] * len(p["midi"])) + "."
        p["words"] = False
    return bad


def render(hour, slot):
    p = voice.plan(hour, slot, nsyl)
    beats = held(p["beats"], p["bpm"])
    with tempfile.TemporaryDirectory() as tmp:
        lead = sing(p["body"], p["midi"], beats, p["lyrics"], p["bpm"], tmp)
        if p["words"] and gate(p, lead, tmp):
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
    ef = os.path.join(d, "engine.meta")
    if not os.path.exists(ef):
        json.dump(ENGINE or engine_id(), open(ef, "w"), sort_keys=True)
    np.save(voice.cache_path(hour, slot) + ".tmp.npy", x)
    os.replace(voice.cache_path(hour, slot) + ".tmp.npy", voice.cache_path(hour, slot))
    p["seconds"] = round(x.shape[1] / SR, 2)
    json.dump(p, open(voice.meta_path(hour, slot), "w"))
    return p


def main(once=False):
    global ENGINE
    ENGINE = engine_id()
    print("engine", ENGINE, flush=True)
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
                    print("sang", hour, slot, p["body"], repr(p["lyrics"]), p["seconds"], "s", "asr", p.get("asr"), flush=True)
                except Exception as e:
                    print("fail", hour, slot, repr(e)[:300], flush=True)
                work += 1
        if os.path.isdir(voice.CACHE):
            for name in os.listdir(voice.CACHE):
                if name.isdigit() and int(name) < now_h - KEEP_HOURS:
                    shutil.rmtree(os.path.join(voice.CACHE, name), ignore_errors=True)
        if once:
            return
        if not work:
            time.sleep(60)


if __name__ == "__main__":
    main(once="--once" in sys.argv)
