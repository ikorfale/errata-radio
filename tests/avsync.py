"""#1103: where does a tapped note land in the public stream, relative to its audio time `at`?
Records https://radio.errata.page/stream.mp3 with byte-arrival times, taps 3 bells at different pitches (one template per pitch, so each match is unambiguous), locates each rendered note in
the recording by matched filter (the note PCM is deterministic: guests.render_note with the logged key), and prints
  offset = (wall time of first stream byte + position of the note in the file) - at
i.e. when a player that starts at the first byte with zero buffer would hear the note, on the server's audio clock.
The play page shows a bloom at at+HEAR, so HEAR should be offset + the browser's start-up buffer.
My own taps show up in the taps log like anyone's (they are excluded from player metrics by key only if listed)."""
import sys, os, time, json, threading, subprocess, urllib.request, numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import guests
from synth import SR
BASE = "https://radio.errata.page"
UA = {"User-Agent": "errata-selftest"}
arr = []; buf = bytearray(); stop = [False]

def rec():
    r = urllib.request.urlopen(urllib.request.Request(BASE + "/stream.mp3", headers=UA), timeout=30)
    while not stop[0]:
        c = r.read(4096)
        if not c: break
        buf.extend(c); arr.append((time.time(), len(buf)))

th = threading.Thread(target=rec, daemon=True); th.start()
time.sleep(6)
ids = []
for i in range(3):
    req = urllib.request.Request(BASE + "/tap", data=json.dumps({"x": (0.97, 0.86, 0.75)[i], "y": 0.05}).encode(),
                                 headers={**UA, "Content-Type": "application/json"})
    d = json.loads(urllib.request.urlopen(req, timeout=10).read()); ids.append(d.get("id")); print("tap", time.time(), d)
    time.sleep(4)
time.sleep(10); stop[0] = True; th.join(5)
t_first = arr[0][0]
notes = json.loads(urllib.request.urlopen(urllib.request.Request(BASE + "/taps.json?since=%f" % (t_first - 30), headers=UA)).read())["notes"]
notes = [n for n in notes if n["id"] in ids]
pcm = subprocess.run(["ffmpeg", "-v", "quiet", "-i", "pipe:0", "-ac", "1", "-ar", str(SR), "-f", "f32le", "pipe:1"],
                     input=bytes(buf), capture_output=True).stdout
x = np.frombuffer(pcm, np.float32)
print("recorded %.1f s, %d bytes, first byte %.3f, backlog burst: %d bytes in first 0.5 s" % (
    len(x) / SR, len(buf), t_first, max(b for t, b in arr if t < t_first + 0.5)))
for n in notes:
    tpl = guests.render_note(n["midi"], n["voice"], n["x"], n["y"], tuple(n["key"]))
    tpl = np.asarray(tpl, np.float64); tpl = tpl.mean(axis=0) if tpl.ndim == 2 else tpl   # render_note returns (2, N)
    tpl = tpl[:int(0.6 * SR)]
    c = np.abs(np.correlate(x, tpl, "valid")) if len(x) < 40 * SR else None
    if c is None: c = np.abs(np.fft.irfft(np.fft.rfft(x, len(x) + len(tpl)) * np.conj(np.fft.rfft(tpl, len(x) + len(tpl)))))[:len(x)]
    k = int(np.argmax(c)); p = k / SR
    ratio = c[k] / (np.median(c) + 1e-12)
    byte_at = next((t for t, b in arr if b >= p * 16000), None)
    print("note %s at %.3f: file pos %.3f s, peak/median %.0f, offset(first byte+pos-at) %+.2f s, byte arrived %+.2f s vs at" % (
        n["id"], n["at"], p, ratio, t_first + p - n["at"], (byte_at or 0) - n["at"]))
