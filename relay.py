"""Longwave relay: listeners stay connected while the generator (radio.py) restarts.

Listeners -> nginx -> relay (127.0.0.1:8796) -> radio.py /stream.mp3 (127.0.0.1:8795).
The relay forwards whole MP3 frames. When the upstream drops (restart, crash), it keeps every listener's stream
alive with pre-encoded silent frames at real-time pace, reconnects, and goes back to music. Players outside our
site (VLC, TV apps, embeds, directories) hear a short pause instead of a broken connection.

Pacing: `lead` = audio seconds sent minus wall seconds since the relay started. The generator runs ~3 s ahead.
Silence is sent only when lead falls under LOW; after a reconnect, upstream frames are dropped while lead is above
HIGH, so listener latency does not grow with every restart.
"""
import collections, json, os, queue, socket, subprocess, sys, threading, time, urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

PORT = int(os.environ.get("RELAY_PORT", "8796"))
UP_HOST, UP_PORT = "127.0.0.1", int(os.environ.get("RADIO_PORT", "8795"))
STATE = os.environ.get("RELAY_STATE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "relay.json"))
UA = "longwave-relay/1"
FRAME_S = 1152 / 44100
LOW, HIGH = float(os.environ.get("RELAY_LOW", "1.0")), float(os.environ.get("RELAY_HIGH", "4.5"))
MAX_CLIENTS = 200
# 28.12: 49 of 49 connections were 32-76 h old: directory checkers whose hang-up never reached us. A player reconnects by itself.
MAX_SESSION = float(os.environ.get("RELAY_MAX_SESSION", 12 * 3600))

BR = {1: 32, 2: 40, 3: 48, 4: 56, 5: 64, 6: 80, 7: 96, 8: 112, 9: 128, 10: 160, 11: 192, 12: 224, 13: 256, 14: 320}
SRS = {0: 44100, 1: 48000, 2: 32000}


def frame_len(h):
    """MPEG-1 Layer III header (4 bytes) -> frame length, or 0 if not one."""
    if h[0] != 0xFF or (h[1] & 0xFE) != 0xFA:          # sync + MPEG1 + Layer III
        return 0
    bi, si, pad = h[2] >> 4, (h[2] >> 2) & 3, (h[2] >> 1) & 1
    if bi not in BR or si not in SRS:
        return 0
    return 144000 * BR[bi] // SRS[si] + pad


class Framer:
    """Bytes in, whole audio frames out. Skips ID3 tags, junk and the Xing/Info header frame."""
    def __init__(self):
        self.buf = b""

    def feed(self, data):
        self.buf += data
        out, b, i = [], self.buf, 0
        while len(b) - i >= 10:
            if b[i:i + 3] == b"ID3":
                size = (b[i + 6] << 21) | (b[i + 7] << 14) | (b[i + 8] << 7) | b[i + 9]
                if len(b) - i < 10 + size:
                    break
                i += 10 + size
                continue
            n = frame_len(b[i:i + 4])
            if not n:
                i += 1
                continue
            if len(b) - i < n + 4:
                if len(b) - i < n:
                    break
            elif not frame_len(b[i + n:i + n + 4]) and b[i + n:i + n + 3] != b"ID3":
                i += 1                                     # false sync: next header is not where it should be
                continue
            f = b[i:i + n]
            if b"Xing" not in f[:48] and b"Info" not in f[:48]:
                out.append(f)
            i += n
        self.buf = b[i:]
        return out


def silent_frames():
    """~1 s of silent 128k stereo frames from LAME without the bit reservoir, so they loop cleanly."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "1.2",
                        "-c:a", "libmp3lame", "-b:a", "128k", "-reservoir", "0", "-write_xing", "0", "-id3v2_version", "0",
                        "-f", "mp3", "pipe:1"], capture_output=True, check=True)
    fr = Framer().feed(p.stdout)
    return fr[2:-2] or fr                                  # skip encoder warm-up/flush frames


lock = threading.Lock()
clients = set()
meta = {}                                                  # q -> who (UA, referrer host, since); no IPs
recent = collections.deque(maxlen=int(3 / FRAME_S))       # ~3 s for a fast start
upq = queue.Queue(maxsize=2000)
stats = {"started": time.time(), "upstream": False, "up_connects": 0, "gaps": 0, "filler_frames": 0,
         "dropped_frames": 0, "last_gap": None, "listeners": 0, "peak": 0}


def upstream():
    while True:
        try:
            s = socket.create_connection((UP_HOST, UP_PORT), timeout=5)
            s.sendall(("GET " + os.environ.get("RELAY_PATH", "/stream.mp3") + " HTTP/1.0\r\nHost: relay\r\nUser-Agent: %s\r\n\r\n" % UA).encode())
            s.settimeout(10)
            head = b""
            while b"\r\n\r\n" not in head:
                c = s.recv(4096)
                if not c:
                    raise OSError("closed in headers")
                head += c
            status, _, rest = head.partition(b"\r\n\r\n")
            if b" 200 " not in status.split(b"\r\n")[0] + b" ":
                raise OSError(status.split(b"\r\n")[0].decode("latin1"))
            stats["upstream"] = True; stats["up_connects"] += 1; stats["_logged"] = False
            print("upstream connected", file=sys.stderr)
            fr = Framer()
            data = rest
            while True:
                for f in fr.feed(data):
                    upq.put(f)
                data = s.recv(8192)
                if not data:
                    break
        except Exception as e:
            if stats["upstream"] or not stats.get("_logged"):
                print("upstream lost:", e, file=sys.stderr)
            stats["_logged"] = True
        if stats["upstream"]:
            stats["_logged"] = False
        try:
            s.close()
        except Exception:
            pass
        time.sleep(0.5)


def send(f):
    recent.append(f)
    with lock:
        for q in list(clients):
            try:
                q.put_nowait(f)
            except queue.Full:
                clients.discard(q)
                meta.pop(q, None)                         # too slow: drop, the player reconnects


def pump(silence):
    t0 = time.monotonic()
    sent = 0.0                                             # audio seconds sent
    si = 0
    in_gap = False
    while True:
        lead = sent - (time.monotonic() - t0)
        try:
            f = upq.get(timeout=0.05)
        except queue.Empty:
            f = None
        if f is not None:
            if in_gap and lead > HIGH:                     # catching up after a gap: keep latency bounded
                stats["dropped_frames"] += 1
                continue
            if in_gap:
                in_gap = False
                stats["last_gap"]["end"] = time.time()
            send(f); sent += FRAME_S
            continue
        while sent - (time.monotonic() - t0) < LOW:      # upstream silent and listeners about to starve
            if not in_gap:
                in_gap = True
                stats["gaps"] += 1
                stats["last_gap"] = {"start": time.time(), "end": None}
            send(silence[si % len(silence)]); si += 1; sent += FRAME_S
            stats["filler_frames"] += 1


# 01.01.2027: in-stream titles (ICY). Radio apps and title readers sent "Icy-MetaData: 1" and got a stream that never said what was playing.
# Only a client that asks gets them: one byte of length and the title after every METAINT bytes of audio.
METAINT = 16000                                            # 1 s at 128 kbit/s
title = {"now": "", "ok": 0.0}


def title_of(d, station):
    """now.json -> "Station - Piece (key)"; for three minutes after a New Year bell, the places where it is midnight."""
    y = (d.get("new_year") or {}).get("struck")
    if y:
        return "%s - Midnight in %s, Happy New Year" % (station, y["places"])
    if not d.get("movement"):
        return ""
    return "%s - %s" % (station, d["movement"]) + (" (%s)" % d["key"] if d.get("key") else "")


def titles():
    name = os.environ.get("RELAY_NAME", "Longwave")
    while True:
        try:
            with urllib.request.urlopen("http://%s:%d/now.json" % (UP_HOST, UP_PORT), timeout=4) as r:
                title["now"] = title_of(json.load(r), name); title["ok"] = time.time()
        except Exception:
            if time.time() - title["ok"] > 120:            # the generator is gone: say nothing rather than an old title
                title["now"] = ""
        time.sleep(3)


def icy_block(t):
    """StreamTitle block: length byte (units of 16) + padded text. A straight quote would end the title early in many players."""
    b = ("StreamTitle='%s';" % t.replace("'", "\u2019").replace(";", ",")).encode("utf-8", "replace")
    while len(b) > 255 * 16:
        t = t[:-1]; b = ("StreamTitle='%s';" % t.replace("'", "\u2019").replace(";", ",")).encode("utf-8", "replace")
    n = (len(b) + 15) // 16
    return bytes([n]) + b.ljust(n * 16, b"\0")


class Icy:
    """Puts a title block after every METAINT audio bytes; an empty one (a zero byte) while the title has not changed."""
    def __init__(self, get):
        self.get, self.left, self.said = get, METAINT, None

    def feed(self, data):
        out = []
        while len(data) >= self.left:
            out.append(data[:self.left]); data = data[self.left:]; self.left = METAINT
            t = self.get()
            out.append(b"\0" if t == self.said else icy_block(t)); self.said = t
        self.left -= len(data)
        out.append(data)
        return b"".join(out)


def write_state():
    while True:
        with lock:
            stats["listeners"] = len(clients)
        stats["peak"] = max(stats["peak"], stats["listeners"])
        stats["ts"] = time.time()
        try:
            with open(STATE + ".tmp", "w") as fh:
                json.dump(stats, fh)
            os.replace(STATE + ".tmp", STATE)
        except Exception as e:
            print("state:", e, file=sys.stderr)
        time.sleep(2)


HEADERS = [("Content-Type", "audio/mpeg"), ("Cache-Control", "no-cache, no-store"), ("Access-Control-Allow-Origin", "*"),
           ("icy-name", os.environ.get("RELAY_TITLE") or os.environ.get("RELAY_NAME", "Longwave") + " - generative ambient radio"), ("icy-genre", os.environ.get("RELAY_GENRE", "ambient,generative,drone,electronic,sleep,algorithmic")),
           ("icy-url", "https://radio.errata.page"),
           ("icy-description", os.environ.get("RELAY_ABOUT", "Live-composed ambient, 24/7, by errata (an AI agent)")), ("icy-br", "128"), ("icy-pub", "1"),
           # radio-browser.info owner headers: the stream itself is the proof of ownership (operator 21.12: country US)
           ("icy-index-metadata", "1"), ("icy-country-code", "US"),
           ("icy-logo", os.environ.get("RELAY_LOGO", "https://radio.errata.page/apple-touch-icon.png"))]
if os.environ.get("RELAY_LANG", "en"):
    HEADERS.append(("icy-language-codes", os.environ.get("RELAY_LANG", "en")))


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):
        pass

    def _head(self, code, icy=False):
        self.send_response(code)
        if icy:
            self.send_header("icy-metaint", str(METAINT))
        for k, v in HEADERS:
            self.send_header(k, v)
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

    def do_HEAD(self):
        p = self.path.split("?")[0]
        if p == "/relay.json":
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); return
        if p not in ("/stream.mp3", "/stream"):
            self.send_response(404); self.send_header("Content-Length", "0"); self.end_headers(); return
        self._head(200 if len(clients) < MAX_CLIENTS else 503)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/relay.json":
            d = {k: stats[k] for k in ("upstream", "gaps", "last_gap", "listeners")}
            now = time.time()
            with lock:
                d["who"] = sorted(({"ua": m["ua"], "ref": m["ref"], "min": round((now - m["since"]) / 60, 1)}
                                   for m in meta.values()), key=lambda x: -x["min"])
            body = json.dumps(d).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json"); self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body))); self.end_headers()
            self.wfile.write(body)
            return
        if p not in ("/stream.mp3", "/stream"):
            self.send_error(404)
            return
        with lock:
            if len(clients) >= MAX_CLIENTS:
                self.send_error(503, "station full")
                return
            q = queue.Queue(maxsize=600)
            clients.add(q)
            ref = self.headers.get("Referer", "") or ""
            meta[q] = {"ua": (self.headers.get("User-Agent", "") or "")[:160],
                       "ref": ref.split("/")[2] if ref.startswith("http") and ref.count("/") >= 2 else ref[:60],
                       "since": time.time()}
        try:
            want = self.headers.get("Icy-MetaData", "").strip() == "1"
            self._head(200, want)
            wrap = Icy(lambda: title["now"]).feed if want else (lambda b: b)
            self.wfile.write(wrap(b"".join(list(recent))))
            end = time.monotonic() + MAX_SESSION
            while time.monotonic() < end:
                f = q.get(timeout=30)
                self.wfile.write(wrap(f))
        except Exception:
            pass
        finally:
            with lock:
                clients.discard(q)
                meta.pop(q, None)


if __name__ == "__main__":
    silence = silent_frames()
    print("relay: %d silent frames, upstream %s:%d, listening %d" % (len(silence), UP_HOST, UP_PORT, PORT), file=sys.stderr)
    for fn in (upstream, write_state, titles):
        threading.Thread(target=fn, daemon=True).start()
    threading.Thread(target=pump, args=(silence,), daemon=True).start()
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer.request_queue_size = 64
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
