#!/usr/bin/env python3
"""Renders Longwave's sung phrases ahead of time: for the current and next UTC hour, every phrase
voice.plan() asks for is sung by the CHIMERA CLI (lead, plus a harmony voice when planned), resampled
to the station rate, panned, and stored as voice_cache/<hour>/<slot>.npy (+ .json with the lyrics).
Old hours are deleted. Runs as its own user service so a slow render never stalls the stream."""
import json, os, re, select, shutil, subprocess, sys, tempfile, time
import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import voice
from synth import SR, rng_for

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


ASR = [os.path.expanduser("~/asr/venv/bin/python"), os.path.join(os.path.dirname(os.path.abspath(__file__)), "hear_local.py"), "-"]
MAX_WER = 0.34   # a worded phrase the recogniser cannot follow is not sung with those words (asr/PREREG.md)
TRIES = 3        # the written line, then up to two others with as many syllables on the same notes


class Ear:
    """The local recogniser (1.2 GB while loaded) as a child process: started for the first worded line of a batch,
    closed when the batch is over. hear() returns the text, '' for silence, None if it does not work."""
    p = None

    def hear(self, wav, timeout=90):
        try:
            if self.p is None or self.p.poll() is not None:
                self.p = subprocess.Popen(ASR, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            self.p.stdin.write(wav + "\n"); self.p.stdin.flush()
            if not select.select([self.p.stdout], [], [], timeout)[0]:
                raise TimeoutError("recogniser silent for %d s" % timeout)
            return json.loads(self.p.stdout.readline())["text"]
        except Exception as e:
            print("ear", repr(e)[:200], flush=True)
            self.close()
            return None

    def close(self):
        if self.p is not None:
            self.p.kill(); self.p.wait(); self.p = None


EAR = Ear()


def heard(x, tmp):
    """What a speech recogniser hears in the solo lead. '' = no words, None = no recogniser."""
    wav = os.path.join(tmp, "asr.wav")
    wavfile.write(wav, SR, (x / (np.abs(x).max() + 1e-9) * 0.9 * 32767).astype(np.int16))
    return EAR.hear(wav)


def wer(ref, hyp):
    norm = lambda t: re.findall(r"[a-z]+", t.lower().replace("harbor", "harbour"))
    a, b = norm(ref), norm(hyp)
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j-1] + 1, prev + (a[i-1] != b[j-1]))
    return d[-1] / max(len(a), 1)


def vocalise(p):
    p["sung_as_written"] = p.get("sung_as_written", p["lyrics"])
    v = ["ah", "oh", "ooh", "ay", "ee", "oo"][(p["hour"] * 1000 + p["slot"]) % 6]
    p["lyrics"] = " ".join([v] * len(p["midi"])) + "."
    p["words"] = False


def another(p, k, used):
    """Another line of the same programme with the same number of syllables, so the melody stays as planned."""
    r = rng_for("voice-retry", p["hour"], p["slot"], k)
    for _ in range(300):
        t = voice.line(r, p["daypart"])
        if t not in used and nsyl(t) == len(p["midi"]):
            return t
    return None


def sing_words(p, beats, tmp):
    """Words only if they survive: most of CHIMERA's English is unintelligible, and the line decides, not the voice
    (asr/: openings pass from 0 of 9 to 4 of 4). So a line nobody could follow is swapped for another on the same notes,
    at most TRIES in all, and only then sung as a vocalise. Fails closed: no recogniser, no words."""
    tries, text, used = [], p["lyrics"], set()
    for k in range(TRIES):
        if k:
            text = another(p, k, used)
            if text is None:
                break
        used.add(text)
        lead = sing(p["body"], p["midi"], beats, text, p["bpm"], tmp)
        h = heard(lead, tmp)
        w = None if h is None else round(wer(text, h), 2)
        tries.append({"line": text, "heard": h, "wer": w})
        if h is None or w <= MAX_WER:
            break
    ok = tries[-1]["wer"] is not None and tries[-1]["wer"] <= MAX_WER
    p["asr"] = {"heard": tries[-1]["heard"], "wer": tries[-1]["wer"], "fallback": not ok, "by": "parakeet-tdt-0.6b-v2", "tries": tries}
    if ok:
        if len(tries) > 1:
            p["sung_as_written"] = p["lyrics"]
        p["lyrics"] = tries[-1]["line"]
        return lead
    vocalise(p)
    return sing(p["body"], p["midi"], beats, p["lyrics"], p["bpm"], tmp)


def render(hour, slot):
    p = voice.plan(hour, slot, nsyl)
    beats = held(p["beats"], p["bpm"])
    with tempfile.TemporaryDirectory() as tmp:
        lead = sing_words(p, beats, tmp) if p["words"] else sing(p["body"], p["midi"], beats, p["lyrics"], p["bpm"], tmp)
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
        EAR.close()
        if once:
            return
        if not work:
            time.sleep(60)


if __name__ == "__main__":
    main(once="--once" in sys.argv)
