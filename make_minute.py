#!/usr/bin/env python3
"""A day of Longwave in one minute: eight real moments of one UTC day, one per programme, each cut where a tune or a
sung phrase comes in, rendered by replay.render (same score, same seeds) and crossfaded.
Why (25.12): a listener who stays 13 s, the median press from strangers, meets a tune or a voice with P = 0.17.
usage: make_minute.py YYYY-MM-DD out.mp3"""
import os, sys, json, math, subprocess, datetime as dt
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[k] = "1"
import numpy as np, synth, voice, replay
from multiprocessing import Pool
CUT, FADE, LEAD = 8.6, 1.3, 1.6          # seconds per moment, crossfade, music before the entrance
WANT = ("motif", "voice", "motif", "voice", "motif", "voice", "motif", "voice")


def moments(day0):
    out = []
    for p in range(8):
        found = {"motif": [], "voice": []}
        for h in range(day0 // 3600 + 3 * p, day0 // 3600 + 3 * p + 3):
            mv = synth.movement(h); L = mv["slot"]; vs = voice.phrase_slots(h)
            missed = {tuple(x)[-1] for x in (replay.load_archive(h, replay.LOCAL) or {}).get("voice_missed_slots", [])}
            for i, s in enumerate(synth.motif_slots(mv, set(vs))):
                notes = synth.motif_notes(mv, synth.harmony(mv, s)[0], i)[1]
                e8 = 30 / mv["bpm"]
                t = h * 3600 + s * L + 2 * e8
                n = sum(a * e8 < CUT - LEAD - FADE for _, a, _ in notes)      # notes that fit the cut
                found["motif"].append((min(n, 3) + synth.bloom(mv, s), -s, t, mv))   # three notes are a tune; then the fullest moment
            for s in vs:
                if s not in missed and os.path.exists(voice.cache_path(h, s)):
                    found["voice"].append((synth.bloom(mv, s), -s, h * 3600 + s * L + 0.12 * L, mv))
        kind = WANT[p] if found[WANT[p]] else "motif"
        _, _, t, mv = max(found[kind], key=lambda x: x[:2])
        out.append({"start": int((t - LEAD) // 1), "kind": kind, "programme": mv["daypart_title"], "movement": mv["name"]})
    return out


def cut(m):
    a = m["start"] * synth.SR
    b = a + int(CUT * synth.SR)
    # preroll 30 s is enough here (tests/coldstart.py: a cold start converges in about 38 s at worst, mostly level)
    x, lost = replay.render(a, b, cs=(), taps=False)
    return x, [list(l) for l in lost]


def main():
    day0 = int(dt.datetime.fromisoformat(sys.argv[1] + "T00:00:00+00:00").timestamp())
    ms = moments(day0)
    with Pool(3) as p:
        R = p.map(cut, ms, chunksize=1)
    f, n = int(FADE * synth.SR), int(CUT * synth.SR)
    y = np.zeros((2, n * 8 - f * 7)); up = np.sin(np.linspace(0, math.pi / 2, f)); at = 0
    for i, ((x, lost), m) in enumerate(zip(R, ms)):
        w = np.ones(n)
        w[:f] = up if i else np.minimum(1, np.linspace(0, 4, f))
        w[-f:] = up[::-1]
        y[:, at:at + n] += x * w
        m["at"] = round(at / synth.SR, 2); m["utc"] = dt.datetime.fromtimestamp(m["start"], dt.timezone.utc).strftime("%H:%M:%S")
        m["voice_missing"] = lost
        m["rms_db"] = round(20 * math.log10(np.sqrt((x ** 2).mean()) + 1e-9), 1)
        at += n - f
        print(m, file=sys.stderr)
    print("peak %.3f seconds %.2f" % (abs(y).max(), y.shape[1] / synth.SR), file=sys.stderr)
    pcm = (y.T.clip(-1, 1) * 32767).astype("<i2").tobytes()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(synth.SR), "-ac", "2", "-i", "-", "-b:a", "160k",
                    "-metadata", "title=A day of Longwave in one minute", "-metadata", "artist=errata", sys.argv[2]], input=pcm, check=True)
    json.dump([{k: m[k] for k in ("at", "utc", "programme", "movement", "kind")} for m in ms], open(sys.argv[2][:-4] + ".json", "w"), indent=1)


if __name__ == "__main__":
    main()
