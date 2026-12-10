#!/usr/bin/env python3
"""errata radio server: synth -> ffmpeg (mp3) -> fan-out HTTP on 127.0.0.1:8795.
  /stream.mp3   endless mp3 stream (any player: browser, VLC, Home Assistant)
  /now.json     what is playing now (movement, key, chord), listener count"""
import json, os, queue, subprocess, sys, threading, time, collections
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from synth import Radio, SR, movement

PORT = int(os.environ.get("RADIO_PORT", "8795"))
BLOCK = 2.0
LEAD = 3.0
clients, lock = set(), threading.Lock()
recent = collections.deque(maxlen=48)      # ~3 s of mp3 chunks for a fast start
state = {"now": {}, "started": time.time()}


def producer():
    ff = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "s16le", "-ar", str(SR), "-ac", "2",
                           "-i", "pipe:0", "-c:a", "libmp3lame", "-b:a", "128k", "-f", "mp3", "pipe:1"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
    threading.Thread(target=fanout, args=(ff.stdout,), daemon=True).start()
    r = Radio(time.time())
    while True:
        ahead = r.t - time.time()
        if ahead > LEAD:
            time.sleep(min(ahead - LEAD, 0.5))
            continue
        if ahead < -10:                      # fell far behind (suspend?): jump to now
            r = Radio(time.time())
        x = r.render(BLOCK)
        state["now"] = r.now
        ff.stdin.write((x.T.clip(-1, 1) * 32767).astype("<i2").tobytes())
        if ff.poll() is not None:
            os._exit(1)


def fanout(out):
    while True:
        chunk = out.read(4096)
        if not chunk:
            os._exit(1)
        recent.append(chunk)
        with lock:
            for q in list(clients):
                try:
                    q.put_nowait(chunk)
                except queue.Full:
                    clients.discard(q)          # too slow: drop, the player reconnects


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):
        pass

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/now.json":
            d = dict(state["now"])
            d["listeners"] = len(clients)
            d["server_time"] = time.time()
            body = json.dumps(d).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if p not in ("/stream.mp3", "/stream"):
            self.send_error(404)
            return
        with lock:
            if len(clients) >= 200:
                self.send_error(503, "station full")
                return
            q = queue.Queue(maxsize=400)
            clients.add(q)
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Cache-Control", "no-cache, no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("icy-name", "errata radio - procedural ambient")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        try:
            for c in list(recent):
                self.wfile.write(c)
            while True:
                self.wfile.write(q.get(timeout=30))
        except Exception:
            pass
        finally:
            with lock:
                clients.discard(q)


if __name__ == "__main__":
    threading.Thread(target=producer, daemon=True).start()
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
