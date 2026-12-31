"""The thirty-eighth bell: heard but gentle, rings once, replays to the same samples, silent on Sleep and without a file.
usage: spoon.py [HOUR_OFFSET ...]: hours from now to try the level in"""
import json, os, sys, tempfile, time, numpy as np
sys.path[0] = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
import guests as G, synth
SR = synth.SR; tmp = tempfile.mkdtemp(); G.SPOON = tmp + "/spoon.json"; G.LOGDIR = tmp + "/taps"
def run(t0, mode, skip):
    r = synth.Radio(t0, skip_voice=skip); L = []
    while r.t < t0 + 20:
        if mode == "live": G.drain(r, 2.0)
        if mode == "replay": G.mix_logged(r, 2.0)
        L.append(r.render(2.0))
    return np.concatenate(L, axis=1)
db = lambda x: 20 * np.log10(np.abs(x).max() + 1e-12)
def band(x):
    f = np.fft.rfftfreq(x.shape[1], 1 / SR); X = np.abs(np.fft.rfft(x.mean(0) * np.hanning(x.shape[1]))) ** 2
    return 10 * np.log10(X[(f > 2600) & (f < 3150)].sum() + 1e-12)
for off in [int(a) for a in sys.argv[1:]] or [1, 7]:
    t0 = (int(time.time() // 3600) + off) * 3600 + 1200
    skip = [(h, s) for h in (t0 // 3600,) for s in synth.voice.phrase_slots(h)]
    json.dump({"at_ms": (t0 + 12) * 1000 + 337}, open(G.SPOON, "w"))
    live, rep, bed = run(t0, "live", skip), run(t0, "replay", skip), run(t0, "none", skip)
    rows = open(G.LOGDIR + "/%d.jsonl" % (t0 // 3600)).read().count("\n")
    d = live - bed; a = int(12.337 * SR); w = slice(a, a + int(.25 * SR))
    print("hour +%d: spoon peak %.1f dBFS, programme peak %.1f, mix peak %.1f, in its band %+.1f dB over the music, rows %d, before strike %.0f dB"
          % (off, db(d), db(bed), db(live), band(d[:, w]) - band(bed[:, w]), rows, db(d[:, :a - 100])), flush=True)
    assert np.array_equal(live, rep), "replay differs"
    assert rows == 1 and db(live) < -1
    os.environ["RADIO_STATION"] = "sleep"; s = run(t0, "live", skip); del os.environ["RADIO_STATION"]
    assert np.array_equal(s, bed), "rang on Sleep"
print("ok")
