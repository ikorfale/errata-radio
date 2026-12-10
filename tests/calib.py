"""Measure integrated loudness of every programme (3 hours each, 20 s at minute 10) on a fixed day.
Prints measured LUFS per daypart and the trim (dB) toward TARGET."""
import sys, os, subprocess, re, json, wave, tempfile, numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from synth import Radio, SR, DAYPARTS
DAY = 1765324800
TARGET = {"deep-night": -20, "before-dawn": -19, "dawn": -17, "morning": -16, "noon": -16,
          "afternoon": -16, "dusk": -17, "night": -19}
def lufs(x):
    f = tempfile.mktemp(suffix=".wav")
    with wave.open(f, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x.T.clip(-1, 1) * 32767).astype("<i2").tobytes())
    e = subprocess.run(["ffmpeg", "-nostats", "-i", f, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    os.remove(f); t = e[e.rfind("Summary:"):]
    return float(re.search(r"I:\s+(-?[\d.]+)", t).group(1)), float(re.search(r"Peak:\s+(-?[\d.]+)", t).group(1))
out = {}
for i, dp in enumerate(DAYPARTS):
    vals = []
    for h in range(3):
        t0 = DAY + (3 * i + h) * 3600 + 600
        r = Radio(t0 - 10)
        for _ in range(5): r.render(2.0)
        x = np.concatenate([r.render(2.0) for _ in range(10)], axis=1)
        vals.append(lufs(x))
    I = [v[0] for v in vals]; P = [v[1] for v in vals]
    out[dp["id"]] = {"lufs": I, "peak": P, "mean": round(float(np.mean(I)), 1), "trim": round(TARGET[dp["id"]] - float(np.mean(I)), 1)}
    print(dp["id"], json.dumps(out[dp["id"]]), flush=True)
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "calib.json"), "w"), indent=1)
