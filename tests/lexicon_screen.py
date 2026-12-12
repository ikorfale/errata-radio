"""Which pool words survive CHIMERA singing? Sing each noun of voice.NOUN alone ("The harbour.")
in the female and male bodies, transcribe, and score the share of its words heard.
Output: OUTDIR/lexicon.json {noun: {"female": wer, "male": wer, "heard": {...}}}.
Usage: python tests/lexicon_screen.py OUTDIR"""
import json, os, subprocess, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from voice import NOUN
from intelligibility import render, wer, OA


def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "lexicon.json")
    res = json.load(open(path)) if os.path.exists(path) else {}
    nouns = sorted({n for pool in NOUN.values() for n in pool})
    for i, noun in enumerate(nouns):
        if noun in res:
            continue
        text = noun[0].upper() + noun[1:] + "."
        row = {"heard": {}}
        for body in ("female", "male"):
            out = os.path.join(outdir, f"{i}_{body}")
            render("base", text, body, out, np.random.default_rng(i))
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", out + ".wav", out + ".mp3"], check=True)
            heard = (subprocess.run([OA, "hear", out + ".mp3"], capture_output=True, text=True).stdout.strip().splitlines() or [""])[-1]
            row[body] = wer(text, heard); row["heard"][body] = heard
            for f in (out + ".wav", out + ".json"):
                if os.path.exists(f):
                    os.remove(f)
        res[noun] = row
        json.dump(res, open(path, "w"), indent=1)
        print(f"{row['female']:.2f} {row['male']:.2f} {noun!r} -> {row['heard']}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
