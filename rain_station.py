#!/usr/bin/env python3
"""Longwave Rain: rain and nothing else, 24/7. No music, no voices, no thunder, no loop.
  python3 rain_station.py                      serve /stream.mp3 and /now.json on 127.0.0.1:RAIN_PORT (relay.py sits in front)
  python3 rain_station.py render START SECONDS OUT.wav   the same rain offline, START = unix seconds

Everything is computed: three noise layers (a low body, the main wash, a fine hiss) whose strengths drift separately, and
thousands of separate drops a minute, each with its own pitch, size and place. How hard it rains is a pure function of the
clock (`weather`), so the site can say what is coming; the noise itself is seeded per 2 s block."""
import collections, json, math, os, queue, subprocess, sys, threading, time, wave
import numpy as np
from scipy.signal import butter, sosfilt
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

SR, BLOCK = 44100, 2
N = SR * BLOCK
PORT = int(os.environ.get("RAIN_PORT", "8801"))
LEAD = 4.0
TAIL = int(0.12 * SR)
GAIN = 1.3


def weather(t):
    """0.12 (a drizzle) .. 1 (a downpour). Four slow waves with unrelated periods, 11 to 97 minutes: nothing sudden."""
    m = t / 60
    v = (0.40 * math.sin(math.tau * m / 97) + 0.28 * math.sin(math.tau * m / 41 + 1.3)
         + 0.20 * math.sin(math.tau * m / 23.7 + 4.1) + 0.12 * math.sin(math.tau * m / 11.3 + 2.2))
    return 0.56 + 0.44 * v


def name(w):
    return "Downpour" if w > 0.78 else "Heavy rain" if w > 0.62 else "Steady rain" if w > 0.42 else "Light rain" if w > 0.26 else "Drizzle"


def grains():
    """A bank of drops, small and high to big and low. A drop is a short burst of splash with a faint falling ring."""
    r = np.random.default_rng(1927); out = []
    for i in range(480):
        size = r.random() ** 2.2                                      # few big ones
        f = 3600 * (1 - 0.78 * size) * r.uniform(0.75, 1.3)
        d = r.uniform(0.003, 0.008) * (1 + 1.6 * size)
        t = np.arange(min(TAIL, int(9 * d * SR))) / SR
        ring = np.sin(math.tau * f * (t - 0.0009 * (1 - np.exp(-t / 0.004)))) * np.exp(-t / d)
        sos = butter(2, [min(f * 0.5, 5000), min(f * 2.4, 11000)], "band", fs=SR, output="sos")
        splash = sosfilt(sos, r.standard_normal(len(t))) * np.exp(-t / (d * 0.7))
        g = (0.35 * ring + 0.9 * splash) * (1 - np.exp(-t / 0.0006)) * np.clip((t[-1] - t) / 0.002, 0, 1)
        out.append((g / np.sqrt(np.sum(g * g)) * (0.35 + 1.5 * size)).astype("f4"))
    return out


class Rain:
    def __init__(self, t):
        self.t = int(t) // BLOCK * BLOCK
        self.bank = grains()
        self.sos = [butter(1, [45, 260], "band", fs=SR, output="sos"),      # body: rain on ground and roof, far off
                    butter(1, [380, 2600], "band", fs=SR, output="sos"),    # wash
                    butter(1, [3200, 8500], "band", fs=SR, output="sos")]   # hiss
        self.zi = [np.zeros((s.shape[0], 2, 2)) for s in self.sos]
        self.carry = np.zeros((2, TAIL))
        for _ in range(2):                                                   # settle the filters
            self.noise(np.random.default_rng(self.t - 1))

    def noise(self, r):
        out = []
        for i, s in enumerate(self.sos):
            mono, side = r.standard_normal((1, N)), r.standard_normal((2, N))
            x = 0.35 * mono + 0.94 * side                                    # wide, but not hollow in the middle
            y, self.zi[i] = sosfilt(s, x, axis=1, zi=self.zi[i])
            out.append(y)
        return out

    def render(self):
        t = self.t; r = np.random.default_rng([82, t])
        u = t + np.arange(0, N + 1, N // 8) / SR                             # control points, straight lines between
        ctl = lambda f: np.interp(np.arange(N) / SR + t, u, [f(x) for x in u])
        w = ctl(weather)
        gust = lambda a, b, c: ctl(lambda x: 1 + 0.10 * math.sin(math.tau * x / a + c) + 0.07 * math.sin(math.tau * x / b + 2 * c))
        body, wash, hiss = self.noise(r)
        x = (body * 0.50 * (0.35 + 0.65 * w) * gust(29, 71, 0.4) + wash * 0.118 * (0.40 + 0.60 * w) * gust(19, 53, 1.7)
             + hiss * 0.038 * (0.30 + 0.70 * w) * gust(37, 13, 3.0))
        d = np.zeros((2, N + TAIL)); d[:, :TAIL] += self.carry
        wm = float(w.mean())
        k = r.poisson(BLOCK * (28 + 150 * wm))
        at, which, pan = r.integers(0, N, k), r.integers(0, len(self.bank), k), r.uniform(-0.85, 0.85, k)
        amp = 0.12 * r.random(k) ** 2.5 + 0.018                              # most are far, a few are near
        for a, i, p, g in zip(at, which, pan, amp):
            b = self.bank[i]
            d[0, a:a + len(b)] += b * g * math.sqrt((1 - p) / 2); d[1, a:a + len(b)] += b * g * math.sqrt((1 + p) / 2)
        self.carry = d[:, N:].copy()
        self.t += BLOCK
        return np.tanh((x + d[:, :N]) * GAIN)


def pcm(x):
    return (x.T * 32767).astype("<i2").tobytes()


clients, lock = set(), threading.Lock()
ring = collections.deque(maxlen=32)      # ~8 s of mp3: the relay starts that far ahead, so a busy server never leaves a hole in the rain
state = {"t": 0.0}


def now():
    t = state["t"] - LEAD; w = weather(t); n = name(w)
    nxt = next((s for s in range(60, 7200, 60) if name(weather(t + s)) != n), None)
    after = name(weather(t + nxt)) if nxt else n
    return {"t": t, "movement": n, "key": "rain only", "chord": [], "slot_seconds": 60, "reverb_seconds": 0, "brightness": round(0.12 + 0.25 * w, 3),
            "daypart": "night", "daypart_title": "Longwave Rain", "bpm": 0, "layers": ["rain"], "cover": "/covers/night.jpg",
            "intensity": round(w, 3), "next_change": {"name": after, "at": int(t + nxt)} if nxt else None,
            "next_movement_utc": int(t + nxt) if nxt else None, "voice": None, "motif": None, "sky": None, "new_year": None,
            "station": {"id": "rain", "title": "Longwave Rain", "about": "rain only: no music, no voices, no thunder"}, "server_time": time.time()}


def play():
    enc = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", "pipe:0",
                            "-c:a", "libmp3lame", "-b:a", "128k", "-write_xing", "0", "-id3v2_version", "0", "-f", "mp3", "pipe:1"],
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    def fan():
        while True:
            b = os.read(enc.stdout.fileno(), 4096)
            if not b: os._exit(1)                                            # systemd restarts us; the relay covers the gap
            with lock:
                ring.append(b)
                for q in list(clients):
                    try: q.put_nowait(b)
                    except queue.Full: clients.discard(q)
    threading.Thread(target=fan, daemon=True).start()
    st = Rain(time.time())
    while True:
        ahead = st.t - time.time()
        if ahead > LEAD: time.sleep(min(ahead - LEAD, 0.5)); continue
        if ahead < -20: st.t = int(time.time()) // BLOCK * BLOCK             # the server slept: skip, do not race
        try: enc.stdin.write(pcm(st.render())); enc.stdin.flush()
        except OSError: os._exit(1)
        state["t"] = float(st.t)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/now.json":
            b = json.dumps(now()).encode()
            self.send_response(200)
            for k, v in (("Content-Type", "application/json"), ("Cache-Control", "no-store"), ("Access-Control-Allow-Origin", "*"), ("Content-Length", str(len(b)))):
                self.send_header(k, v)
            self.end_headers(); self.wfile.write(b); return
        if p != "/stream.mp3": self.send_error(404); return
        q = queue.Queue(maxsize=400)
        with lock: clients.add(q); head = b"".join(ring)
        try:
            self.send_response(200); self.send_header("Content-Type", "audio/mpeg"); self.end_headers(); self.wfile.write(head)
            while True: self.wfile.write(q.get(timeout=30))
        except Exception: pass
        finally:
            with lock: clients.discard(q)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "render":
        t, secs, out = int(float(sys.argv[2])), int(sys.argv[3]), sys.argv[4]
        st = Rain(t)
        with wave.open(out, "wb") as f:
            f.setnchannels(2); f.setsampwidth(2); f.setframerate(SR)
            for _ in range(secs // BLOCK): f.writeframes(pcm(st.render()))
    else:
        threading.Thread(target=play, daemon=True).start()
        ThreadingHTTPServer.daemon_threads = True
        ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
