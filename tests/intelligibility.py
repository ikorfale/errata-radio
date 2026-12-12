"""How intelligible are the sung words? Render fixed lines several ways with CHIMERA,
transcribe each with a speech recogniser (tools/oa hear), score word error rate (WER).

Variants: base (as voice.plan would sing it), slow (every syllable >= 1 s), low (a fifth lower),
novib (vibrato 0), speech (CHIMERA `render text`, the spoken ceiling).
Usage: python tests/intelligibility.py OUTDIR [--crossed] [lines...]
--crossed: every line in all three bodies, base variant only (separates voice from line)."""
import json, os, re, subprocess, sys
import numpy as np
from scipy.io import wavfile

CHIMERA = os.path.expanduser("~/work/lab/chimera-engine/target/release/chimera")
OA = os.path.expanduser("~/work/tools/oa")
LINES = ["The harbour is calm.", "Turn the slow hours too.", "And here, the square.", "The white wall is kind.",
         "Hold the rain again.", "The streetlight is near.", "Follow the river home.", "The birds and the hill."]


def nsyl(text):
    return len(json.loads(subprocess.run([CHIMERA, "syllables", text], capture_output=True, text=True, check=True).stdout))


def wer(ref, hyp):
    norm = lambda s: re.findall(r"[a-z]+", s.lower().replace("harbor", "harbour"))
    a, b = norm(ref), norm(hyp)
    d = np.zeros((len(a) + 1, len(b) + 1), int); d[:, 0] = range(len(a) + 1); d[0, :] = range(len(b) + 1)
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i, j] = min(d[i-1, j] + 1, d[i, j-1] + 1, d[i-1, j-1] + (a[i-1] != b[j-1]))
    return d[-1, -1] / len(a)


def melody(n, lo, rng):
    m = [lo + int(x) for x in rng.choice([0, 2, 4, 5, 7], n)]
    return m


def render(variant, text, body, out, rng):
    n = nsyl(text)
    bpm = 80
    mel = melody(n, 60 if body == "female" else 50, rng)
    beats = [float(rng.choice([0.5, 1.0, 1.0, 1.5])) for _ in range(n - 1)] + [2.0]
    vib = 30
    if variant == "slow":
        beats = [max(b, 80 / 60) for b in beats]
    if variant == "low":
        mel = [m - 7 for m in mel]
    if variant == "novib":
        vib = 0
    if variant == "speech":
        subprocess.run([CHIMERA, "render", "text", out, text, body], capture_output=True, check=True, timeout=240)
        return
    jf = out + ".json"
    json.dump({"bpm": bpm, "t0": 0.2, "vibrato": vib, "notes": [[m, b] for m, b in zip(mel, beats)], "lyrics": text}, open(jf, "w"))
    subprocess.run([CHIMERA, "render", "notes", jf, out, body], capture_output=True, check=True, timeout=240)


def main(outdir, lines, crossed=False):
    os.makedirs(outdir, exist_ok=True)
    rows = []
    plan = ([(k, t, b, "base") for k, t in enumerate(lines) for b in ("female", "male", "child")] if crossed else
            [(k, t, "female" if k % 2 == 0 else "male", v) for k, t in enumerate(lines)
             for v in ("base", "slow", "low", "novib", "speech")])
    for k, text, body, variant in plan:
        if True:
            rng = np.random.default_rng(k)            # same melody and rhythm for every variant of a line
            out = os.path.join(outdir, f"{k}_{body}_{variant}")
            render(variant, text, body, out, rng)
            wav = out + ".wav" if os.path.exists(out + ".wav") else out
            mp3 = out + ".mp3"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", wav, mp3], check=True)
            heard = subprocess.run([OA, "hear", mp3], capture_output=True, text=True).stdout.strip().splitlines()[-1:]
            heard = heard[0] if heard else ""
            rows.append(dict(line=text, body=body, variant=variant, heard=heard, wer=wer(text, heard)))
            print(f"{rows[-1]['wer']:.2f} {variant:6s} {body:6s} {text!r} -> {heard!r}", flush=True)
    json.dump(rows, open(os.path.join(outdir, "results.json"), "w"), indent=1)
    for key in ("variant", "body"):
        for v in sorted({r[key] for r in rows}):
            w = [r["wer"] for r in rows if r[key] == v]
            print(f"{key} {v:6s} mean WER {np.mean(w):.2f}  lines with WER<=0.25: {sum(x <= .25 for x in w)}/{len(w)}")


if __name__ == "__main__":
    crossed = "--crossed" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--crossed"]
    main(args[0], args[1:] or LINES, crossed)
