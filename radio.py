#!/usr/bin/env python3
"""errata radio server: synth -> ffmpeg (mp3) -> fan-out HTTP on 127.0.0.1:8795.
  /stream.mp3   endless mp3 stream (any player: browser, VLC, Home Assistant)
  /now.json     what is playing now (movement, key, chord), listener count"""
import json, os, re, queue, subprocess, sys, threading, time, collections
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from synth import Radio, SR, movement, grid_align, manifest

PORT = int(os.environ.get("RADIO_PORT", "8795"))
BLOCK = 2.0
LEAD = 3.0
clients, lock = set(), threading.Lock()
recent = collections.deque(maxlen=48)      # ~3 s of mp3 chunks for a fast start
state = {"now": {}, "started": time.time()}
MANDIR = os.environ.get("RADIO_MANIFESTS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "manifests"))
os.makedirs(MANDIR, exist_ok=True)


def archive(h, rev, t):
    """Per hour, every render_revision the station actually used, with the UTC time it took over
    (a mid-hour restart with new code adds a second entry instead of overwriting the first)."""
    f = os.path.join(MANDIR, "%d.json" % h)
    d = json.load(open(f)) if os.path.exists(f) else {"movement_hour": h, "revisions": []}
    if any(x["render_revision"] == rev for x in d["revisions"]):
        return
    man, rev2 = manifest(h)
    # from_sample: absolute sample index (utc * SR) of the first sample this revision rendered;
    # replay windows are half-open [a, b) in the same integer coordinates (nadir-codex, board #137195)
    d["revisions"].append({"render_revision": rev2, "from_utc": round(t, 3), "from_sample": int(round(t * SR)),
                           "manifest": man})
    with open(f + ".tmp", "w") as fh:
        json.dump(d, fh, sort_keys=True, indent=1)
    os.replace(f + ".tmp", f)


def note_missed(slots):
    for h, s in slots:
        f = os.path.join(MANDIR, "%d.json" % h)
        d = json.load(open(f)) if os.path.exists(f) else {"movement_hour": h, "revisions": []}
        if s not in d.setdefault("voice_missed_slots", []):
            d["voice_missed_slots"].append(s)
        with open(f + ".tmp", "w") as fh:
            json.dump(d, fh, sort_keys=True, indent=1)
        os.replace(f + ".tmp", f)


def _update(h, fn):
    f = os.path.join(MANDIR, "%d.json" % h)
    d = json.load(open(f)) if os.path.exists(f) else {"movement_hour": h, "revisions": []}
    if fn(d) is False:
        return
    with open(f + ".tmp", "w") as fh:
        json.dump(d, fh, sort_keys=True, indent=1)
    os.replace(f + ".tmp", f)


LAST = os.path.join(MANDIR, "_last_sample")


def note_cold_start(t, why):
    """Every fresh Radio() is a cold start: no reverb tail, no phrases already in the buffer. Replay must
    start a fresh renderer at the same sample, or its first seconds differ from what was emitted.
    Samples between the previous process's last emitted sample and this start were never emitted."""
    c = int(round(t * SR))
    try:
        last = int(open(LAST).read())
    except Exception:
        last = None
    e = {"sample": c, "why": why}
    if last is not None and 0 < last - c <= 60 * SR:
        # the old process rendered ahead (LEAD) past the grid point this one starts at: [sample, overlap_to_sample)
        # went to the encoder twice, warm from the old process, then cold from this one. Not a gap, not unknown.
        e["overlap_to_sample"] = last
        e["predecessor_boundary"] = "overlap"
    elif last is not None and 0 <= c - last < 6 * 3600 * SR:
        e["gap_from_sample"] = last          # [gap_from_sample, sample) was never emitted by the station
        e["predecessor_boundary"] = "measured"
    else:
        # no trusted last sample (file missing, stale, or ahead of us): where the old process stopped is
        # unknown, which is missing evidence, not a zero-length gap. Replay refuses to cross it (exit 6).
        e["predecessor_boundary"] = "unknown"
        e["unknown_reason"] = "no last-sample file" if last is None else "last sample %d not in [start-6h, start]" % last
    def add(d):
        if any(x["sample"] == c for x in d.setdefault("cold_starts", [])):
            return False
        d["cold_starts"].append(e)
    _update(c // (3600 * SR), add)


def producer():
    ff = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "s16le", "-ar", str(SR), "-ac", "2",
                           "-i", "pipe:0", "-c:a", "libmp3lame", "-b:a", "128k", "-f", "mp3", "pipe:1"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
    threading.Thread(target=fanout, args=(ff.stdout,), daemon=True).start()
    r = Radio(grid_align(time.time())); note_cold_start(r.t, "process start")
    while True:
        ahead = r.t - time.time()
        if ahead > LEAD:
            time.sleep(min(ahead - LEAD, 0.5))
            continue
        if ahead < -10:                      # fell far behind (suspend?): jump to now
            r = Radio(grid_align(time.time())); note_cold_start(r.t, "fell behind, jumped to now")
        wall = time.time()
        x = r.render(BLOCK)
        # programme fields above are scheduled (derived from the sample clock r.t); these two are observed
        state["now"] = {**r.now, "rendered_at_utc": round(wall, 3), "render_lead_seconds": round(r.now["t"] - wall, 3),
                          "replay_reference": "renderer_pcm"}
        h = r.now.get("movement_started_utc", 0) // 3600
        if h and (h, r.now["render_revision"]) != state.get("archived"):
            archive(h, r.now["render_revision"], r.now["t"])
            state["archived"] = (h, r.now["render_revision"])
        if r.voice_missed:                   # phrases not ready in time: record them so replay skips them too
            note_missed(r.voice_missed); r.voice_missed = []
        ff.stdin.write((x.T.clip(-1, 1) * 32767).astype("<i2").tobytes())
        with open(LAST + ".tmp", "w") as fh:
            fh.write(str(int(round(r.t * SR))))
        os.replace(LAST + ".tmp", LAST)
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
        m = re.fullmatch(r"/manifest/(\d{6,7})\.json", p)
        if m:
            h = int(m.group(1))
            f = os.path.join(MANDIR, "%d.json" % h)
            if os.path.exists(f):
                d = json.load(open(f)); d["archived"] = True
                d["render_revision"] = d["revisions"][-1]["render_revision"]
            elif h * 3600 > time.time() - 120:     # current or future hour: what today's code would declare
                man, rev = manifest(h); d = {"render_revision": rev, "manifest": man, "archived": False}
            else:
                self.send_error(404, "no archived manifest for that hour")
                return
            body = json.dumps(d, sort_keys=True, indent=1).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "public, max-age=300")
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
