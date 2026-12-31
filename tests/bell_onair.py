"""Did bell k really go out? Records the live stream around strike k (or reads FILE), renders the same moment with and
without the bell, and fits both to the recording. Bell gain should match the music gain; bells shifted in time are the control.
usage: bell_onair.py K [FILE]    without FILE: start it at least 40 s before the strike"""
import os, subprocess, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy.signal import fftconvolve
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import midnights as M, synth
SR = synth.SR; URL = "https://radio.errata.page/stream.mp3"


def render(k, bell):
    at = M.STRIKES[k][0]; t0 = at - 12
    skip = [(h, s) for h in {int(t0 // 3600), int((at + 20) // 3600)} for s in synth.voice.phrase_slots(h)]
    r = synth.Radio(t0, skip_voice=skip); out = []
    while r.t < at + 12:
        if bell: M.mix(r, 2.0)
        out.append(r.render(2.0))
    return np.concatenate(out, axis=1).mean(0)


if __name__ == "__main__":
    k = int(sys.argv[1]); at, i, _ = M.STRIKES[k]
    if len(sys.argv) > 2: f = sys.argv[2]
    else:
        f = os.path.join(os.environ.get("BELL_DIR") or tempfile.gettempdir(), "bell-%d.mp3" % at)
        time.sleep(max(0, at - 30 - time.time()))
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", URL, "-t", "75", "-c", "copy", f], check=True, timeout=150)
    with ProcessPoolExecutor(2) as p: bed, both = p.map(render, (k, k), (0, 1))
    bell = both - bed
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, "<f4").astype(float); ref = bed[13 * SR:22 * SR]
    e = np.sqrt(np.maximum(fftconvolve(x ** 2, np.ones(len(ref)), "valid"), 1e-9) * (ref ** 2).sum())
    q = fftconvolve(x, ref[::-1], "valid") / e; j = int(q.argmax()); lag = j - 13 * SR
    seg = x[lag + 12 * SR:lag + 20 * SR]

    def fit(s):
        A = np.stack([bed[12 * SR:20 * SR], np.roll(bell, int(s * SR))[12 * SR:20 * SR]], 1)
        return np.linalg.lstsq(A, seg, rcond=None)[0]
    m, b = fit(0); sham = max(abs(fit(s)[1]) for s in (-.5, .5, 1, 1.5, 2))
    ok = q[j] > .8 and .7 < b / m < 1.4 and sham < .5 * b
    print("bell %d %s: %s | strike at %.1f s, music match %.2f, bell/music gain %.2f, largest shifted-bell gain %.2f, peak %.1f dB" % (
        k, M.ZONES[i][1], "ON AIR" if ok else "NOT CONFIRMED", lag / SR + 12, q[j], b / m, sham, 20 * np.log10(abs(x).max())))
