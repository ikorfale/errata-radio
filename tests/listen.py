"""Listen-test (#1023): render segments exactly as radio.py does (2 s blocks) and measure
loudness (EBU R128 via ffmpeg), true peak, and clicks: the largest high-passed sample jump at a
block boundary versus the 99.9th percentile of jumps inside blocks. Writes mp3s for a human ear."""
import sys, os, subprocess, json, re, numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from synth import Radio, SR, movement
from scipy.signal import butter, sosfilt

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
os.makedirs(OUT, exist_ok=True)
DAY = 1765324800  # 2025-12-10T00:00Z, a fixed day so the test is reproducible
SEGS = {"deep-night": DAY + 2 * 3600 + 600, "noon": DAY + 13 * 3600 + 600,
        "dusk": DAY + 19 * 3600 + 600, "night-rain": DAY + 22 * 3600 + 600,
        "boundary-20-21": DAY + 21 * 3600 - 30}
SECS = int(sys.argv[1]) if len(sys.argv) > 1 else 60

def render(t0, secs):
    r = Radio(t0 - 10)                 # 10 s warm-up so reverb/tails are in steady state
    for _ in range(5): r.render(2.0)
    blocks = [r.render(2.0) for _ in range(secs // 2)]
    return np.concatenate(blocks, axis=1).clip(-1, 1)

def r128(wav):
    p = subprocess.run(["ffmpeg", "-nostats", "-i", wav, "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    tail = p[p.rfind("Summary:"):]
    g = lambda k: float(re.search(k + r":\s+(-?[\d.]+|-inf)", tail).group(1))
    return {"I_LUFS": g("I"), "LRA": g("LRA"), "true_peak_dBFS": g("Peak")}

res = {}
hp = butter(4, 4000, "highpass", fs=SR, output="sos")
for name, t0 in SEGS.items():
    x = render(t0, SECS)
    base = os.path.join(OUT, name)
    pcm = (x.T * 32767).astype("<i2")
    import wave
    with wave.open(base + ".wav", "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
    m = r128(base + ".wav")
    h = sosfilt(hp, x, axis=1)
    d = np.abs(np.diff(h, axis=1)).max(axis=0)
    bnd = np.arange(2 * SR, x.shape[1], 2 * SR) - 1
    inside = np.delete(d, np.concatenate([bnd + k for k in (-2, -1, 0, 1)]))
    m.update(click_ratio=round(float(d[bnd].max() / np.percentile(inside, 99.9)), 2),
             hf_share=round(float((h ** 2).mean() / (x ** 2).mean()), 4),
             clipped=int((np.abs(x) > 0.99).sum()), movement=movement(int(t0 // 3600))["daypart"])
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", base + ".wav", "-b:a", "128k", base + ".mp3"])
    os.remove(base + ".wav")
    res[name] = m
    print(name, json.dumps(m), flush=True)
json.dump(res, open(os.path.join(OUT, "listen.json"), "w"), indent=1)
