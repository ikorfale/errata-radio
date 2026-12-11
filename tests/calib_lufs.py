import os, re, subprocess, tempfile, wave
from synth import SR
def lufs(x):
    f = tempfile.mktemp(suffix=".wav")
    with wave.open(f, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x.T.clip(-1, 1) * 32767).astype("<i2").tobytes())
    e = subprocess.run(["ffmpeg", "-nostats", "-i", f, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    os.remove(f); t = e[e.rfind("Summary:"):]
    return float(re.search(r"I:\s+(-?[\d.]+)", t).group(1)), float(re.search(r"Peak:\s+(-?[\d.]+)", t).group(1))
