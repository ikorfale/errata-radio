"""The change of sound and restarts. /usr/bin/python3 tests/warm_switch.py switch|resume|pace
switch: 28 s across the hour WARM_FROM: largest sample step near the joint against the rest, level before and after.
resume: a render started 60 s later must become the same samples. pace: at real speed, the slowest block (station lead 3 s)."""
import os, sys, time, numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import synth
from synth import SR
mode = sys.argv[1]; H = 499593; S = H * 3600
make = lambda t: synth.Radio(t, skip_voice=[(h, i) for h in (H - 1, H, H + 1) for i in synth.voice.phrase_slots(h)])
if mode == "switch":
    r = make(S - 20); x = np.concatenate([r.render(2.0) for _ in range(20)], 1); d = abs(np.diff(x)).max(0)
    j = 20 * SR; print("largest step within 50 ms of the joint", d[j - 2205:j + 2205].max().round(4), "elsewhere", max(d[:j - 2205].max(), d[j + 2205:].max()).round(4))
    print("RMS dB per 4 s", [round(float(10 * np.log10((x[:, k:k + 4 * SR] ** 2).mean())), 1) for k in range(0, 40 * SR, 4 * SR)])
if mode == "resume":
    a, b = make(S + 600), make(S + 660)
    for _ in range(30): a.render(2.0)
    for k in range(26):
        x, y = a.render(2.0), b.render(2.0)
        if k % 5 == 0: print("t+%d s" % (2 * k), "largest difference", int(abs((x * 32767).astype(int) - (y * 32767).astype(int)).max()))
if mode == "pace":
    w = time.time(); r = make(S + 1200); T = []
    for k in range(26):
        while S + 1200 + 2 * k - (S + 1200 + time.time() - w) > 3: time.sleep(.05)
        a = time.time(); r.render(2.0); T.append(time.time() - a)
    import resource; print("peak MB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024); print("block seconds: first two", np.round(T[:2], 2), "slowest after that", round(max(T[2:]), 2), "mean", round(float(np.mean(T[2:])), 2), "cpu s", round(time.process_time(), 1), "of", 2 * len(T))
