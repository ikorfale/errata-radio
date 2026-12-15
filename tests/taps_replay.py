"""#1101: a tap mixed live by guests.drain() and the same tap replayed from its log by guests.mix_logged() must give
identical PCM. Two Radios start at the same audio time; one drains two queued taps, the other reads the log."""
import os, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
d = tempfile.mkdtemp(); os.environ["RADIO_TAPS"] = d
import guests
from synth import Radio
T0 = 1797336000   # an hour start, on the 2 s grid
live, rep, bare = Radio(T0, skip_voice=()), Radio(T0, skip_voice=()), Radio(T0, skip_voice=())
a, b, c = [], [], []
for k in range(4):
    if k == 1:
        assert guests.add(0.123456, 0.2, "1.2.3.4")[0] and guests.add(0.87654, 0.7, "5.6.7.8")[0]
    guests.drain(live, 2.0); a.append(live.render(2.0))
    rows = guests.mix_logged(rep, 2.0, d); b.append(rep.render(2.0)); c.append(bare.render(2.0))
    if rows: print("replayed", [(r["at"], r["key"], r["exact"]) for r in rows])
a, b, c = np.concatenate(a, 1), np.concatenate(b, 1), np.concatenate(c, 1)
diff = float(np.abs(a - b).max())
print("samples %d, max |live - replay| %.3g, guest energy %.3g" % (a.shape[1], diff, float(np.abs(a).max())))
assert diff == 0.0, "replay differs"
none = float(np.abs(a - c).max()); print("negative arm (replay without taps): max diff %.3g" % none)
assert none > 1e-3, "taps not audible: the test could not fail"
print("OK")
