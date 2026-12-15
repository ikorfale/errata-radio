"""#1074 /clip.mp3: a past archived moment renders a 20 s mp3 and the second call is served from cache; the future,
the last minute and an unarchived hour are refused; the per-address limit trips. Runs clip() directly, no server."""
import os, sys, time, subprocess, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import radio
radio.CLIPDIR = tempfile.mkdtemp(prefix="cliptest-")
now = int(time.time())
# newest archived hour that is fully in the past
hs = sorted(int(f[:-5]) for f in os.listdir(radio.MANDIR) if f[:-5].isdigit())
h = max(x for x in hs if (x + 1) * 3600 < now - 120)
t = h * 3600 + 600
s = time.time(); code, out = radio.clip(t, "1.1.1.1"); dt1 = time.time() - s
assert code == 200, (code, out)
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out],
                           capture_output=True, text=True).stdout)
assert 19.5 < dur < 20.6, dur
s = time.time(); code2, out2 = radio.clip(t, "1.1.1.1"); dt2 = time.time() - s
assert code2 == 200 and out2 == out and dt2 < 0.5, (code2, dt2)
assert radio.clip(now + 100, "1.1.1.1")[0] == 400
assert radio.clip(now - 10, "1.1.1.1")[0] == 400
missing = next(x for x in range(min(hs) - 1, 0, -1) if x not in hs)
assert radio.clip(missing * 3600 + 5, "1.1.1.1")[0] == 404
radio._clip_log.extend([(time.time(), "2.2.2.2")] * radio.CLIP_PER_IP)
assert radio.clip(t + 30, "2.2.2.2")[0] == 429
assert not [f for f in os.listdir(radio.CLIPDIR) if ".tmp." in f]
print("ok: render %.1f s, cached %.3f s, mp3 %.2f s; future/last-minute 400, unarchived 404, per-address 429" % (dt1, dt2, dur))
