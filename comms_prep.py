"""Cut NASA Apollo air-to-ground highlight reels into short transmissions for the Longwave 'comms' layer.

Source: archive.org item NasaAudioHighlightReels ("Digitized, cataloged and archived by the Houston Audio Control
Room, at the NASA Johnson Space Center"), Public Domain Mark 1.0; works of the US federal government.

Usage: python3 comms_prep.py            (reads data/comms/src/*.mp3, writes data/comms/clips/*.npy + clips.json)

Each clip is one spoken stretch of 10-40 s, cut on pauses, band-limited to a radio channel (300-3000 Hz),
gently saturated, with a little band-limited hiss and soft edges. Mono float16 at 44.1 kHz.
Clips that are mostly loud wideband noise (launch roar) or mostly silence are dropped."""
import os, json, subprocess, hashlib
import numpy as np
from scipy.signal import butter, sosfilt

SR = 44100
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "data", "comms", "src")
OUT = os.path.join(HERE, "data", "comms", "clips")
CAT = os.path.join(HERE, "comms_clips.json")      # the catalogue is code-reviewed and versioned; audio is not
ITEM = "https://archive.org/details/NasaAudioHighlightReels"


def decode(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(np.float64)


def segments(x):
    """(start, end) sample pairs of speech stretches 10-40 s, split at pauses of >= 0.5 s."""
    hop = SR // 20                                   # 50 ms frames
    n = len(x) // hop
    e = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    db = 20 * np.log10(e)
    floor = np.percentile(db, 15)
    active = db > floor + 12
    out, start, quiet = [], None, 0
    for i, a in enumerate(active):
        if a:
            if start is None:
                start = i
            quiet = 0
        elif start is not None:
            quiet += 1
            length = (i - start) / 20
            if (quiet >= 10 and length >= 10) or length >= 40:
                end = i - quiet + 4
                if (end - start) / 20 >= 10:
                    out.append((max(0, start - 4) * hop, min(n, end) * hop))
                start, quiet = None, 0
            elif quiet >= 40:                         # 2 s of silence before 10 s: drop the fragment
                start, quiet = None, 0
    return out


def radio(seg, seed):
    r = np.random.default_rng(seed)
    hp = butter(4, [300, 3000], btype="bandpass", fs=SR, output="sos")
    y = sosfilt(hp, seg)
    y /= np.sqrt((y ** 2).mean()) + 1e-9
    y = np.tanh(y * 0.6) / 0.6 * 0.25                 # a soft, compressed channel
    hiss = sosfilt(butter(2, [800, 4000], btype="bandpass", fs=SR, output="sos"), r.standard_normal(len(y)))
    y = y + hiss * 0.012
    f = int(0.25 * SR)
    ramp = np.sin(np.linspace(0, np.pi / 2, f)) ** 2
    y[:f] *= ramp
    y[-f:] *= ramp[::-1]
    return y


def main():
    os.makedirs(OUT, exist_ok=True)
    cat = []
    for name in sorted(os.listdir(SRC)):
        if not name.endswith(".mp3"):
            continue
        mission = name.replace("Highlights.mp3", "").replace("Apollo", "Apollo ")
        x = decode(os.path.join(SRC, name))
        kept = 0
        for a, b in segments(x):
            seg = x[a:b]
            # wideband roar (launch, staging) carries most of its energy below 300 Hz or above 3 kHz: skip it
            spec = np.abs(np.fft.rfft(seg[: SR * 8])) ** 2
            fr = np.fft.rfftfreq(min(len(seg), SR * 8), 1 / SR)
            voice_share = spec[(fr > 300) & (fr < 3000)].sum() / (spec.sum() + 1e-12)
            if voice_share < 0.55:
                continue
            cid = "%s-%05d" % (name.replace("Highlights.mp3", "").lower(), a // SR)
            seed = int.from_bytes(hashlib.sha256(cid.encode()).digest()[:8], "little")
            y = radio(seg, seed).astype(np.float16)
            np.save(os.path.join(OUT, cid + ".npy"), y)
            cat.append({"id": cid, "mission": mission, "file": name, "offset_s": round(a / SR, 2),
                        "seconds": round(len(y) / SR, 2), "voice_share": round(float(voice_share), 3),
                        "sha256": hashlib.sha256(y.tobytes()).hexdigest()})
            kept += 1
        print(name, "clips", kept)
    json.dump({"source": ITEM, "credit": "NASA Johnson Space Center, Houston Audio Control Room",
               "license": "Public Domain Mark 1.0 (US government work)", "clips": cat},
              open(CAT, "w"), indent=1)
    print("total", len(cat), "clips,", round(sum(c["seconds"] for c in cat) / 60, 1), "min")


if __name__ == "__main__":
    main()
