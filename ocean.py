"""Live ocean: twice an hour (once in deep night) the station opens a real underwater microphone under the music.

Source: the Orcasound hydrophone network (Salish Sea, Washington State), CC BY-NC-SA 4.0, https://www.orcasound.net/.
Window A plays the newest ~75 s from one station (heard one to three minutes before it airs). Window B replays a recent
minute in which Orcasound's listeners or its AI reported whales; with no fresh report it is another live visit.
The detections are Orcasound's, not ours; now.json says which kind it is, where and when it was recorded.

This layer is not a function of the clock, so it sits outside the renderer: synth.py, manifests and replay are
untouched. Each aired visit is saved for KEEP_H hours so /clip.mp3 can put it back. /clean.mp3 never carries it.
Visits avoid sung phrases and Apollo transmissions. Any failure means a visit without ocean, never a broken stream."""
import calendar, json, math, os, re, subprocess, sys, threading, time, urllib.request
import numpy as np
from synth import SR, STATION, movement, rng_for, comms_plan, motif_slots
import voice

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.environ.get("RADIO_OCEAN", os.path.join(HERE, "data", "ocean"))
ON = not STATION and os.environ.get("RADIO_OCEAN_ON", "1") == "1"
BUCKET = "https://audio-orcasound-net.s3.amazonaws.com"
API = "https://live.orcasound.net/api/json/detections?page%5Blimit%5D=250&sort=-timestamp"
UA = "Longwave-radio/1.0 (+https://radio.errata.page)"
CREDIT = "Orcasound hydrophone network, CC BY-NC-SA 4.0; noise reduced, levelled and mixed with music"
NODES = {   # public stations on live.orcasound.net
    "rpi_orcasound_lab": ("feed_02u8r4ELz2xkCjPTc4yLWE", "Orcasound Lab, Haro Strait"),
    "rpi_sunset_bay": ("feed_02u8r4EPgmlYQmh6gzlGIL", "Sunset Bay, Puget Sound"),
    "rpi_port_townsend": ("feed_02u8r4EPCPy95hn4R4tQfN", "Port Townsend, Admiralty Inlet"),
    "rpi_bush_point": ("feed_02u8r4EOo8cuSHdC7xDqMI", "Bush Point, Whidbey Island"),
    "rpi_north_sjc": ("feed_02u8r4EQ4icI5bWdEhXDOT", "North San Juan Channel"),
    "rpi_andrews_bay": ("feed_02y0cKla21bfTG7d8DQgPl", "Andrews Bay, San Juan Island")}
BY_FEED = {v[0]: k for k, v in NODES.items()}
SECS, FADE, KEEP_H = 76, 7.0, 48
DUCK_DB = -3.5                       # the music steps back while the microphone is open
LUFS = {"live": -29.0, "whales": -25.5}   # the station runs at -18
WHALE_GAIN = 0.5                     # 23.12: whales were too loud; after the limiter, so the peaks drop 6 dB too
STALE_S = 150                        # newest live audio older than this: the station is down, try another


def get(url, timeout=12):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout) as r:
        return r.read()


def busy(hour):
    """Seconds into the hour taken by sung phrases and Apollo transmissions, with air around them."""
    mv = movement(hour); L = mv["slot"]
    vs = voice.phrase_slots(hour)
    out = [(s * L - 4, (s + 1.6) * L + 4) for s in vs]
    for s, c in comms_plan(hour, vs, motif_slots(mv, set(vs))).items():
        out.append((s * L, (s + 0.3) * L + c["seconds"] + 6))
    return out


def visits(hour):
    """[(utc start, window)]: seeded by the hour; a window with no free gap is skipped."""
    b, r, out = busy(hour), rng_for("ocean", hour), []
    wins = [("A", 420, 1680)] + ([] if movement(hour)["daypart"] == "deep-night" else [("B", 2100, 3420)])
    for w, lo, hi in wins:
        free = [t for t in range(lo, hi - SECS, 2) if not any(t < e and t + SECS > s for s, e in b)]
        if free:
            out.append((hour * 3600 + free[int(r.integers(len(free)))], w))
    return out


def detections():
    out = []
    for d in json.loads(get(API))["data"]:
        a = d["attributes"]
        if a.get("feed_id") in BY_FEED and a.get("visible"):
            ts = calendar.timegm(time.strptime(a["timestamp"][:19], "%Y-%m-%dT%H:%M:%S"))
            out.append({"node": BY_FEED[a["feed_id"]], "utc": ts, "category": a["category"], "by": a["source"],
                        "text": a.get("description") or "", "playlist": int(a["playlist_timestamp"])})
    return out


def whale_score(d):
    """How promising a whale report is, from its own note. None = do not use."""
    t = d["text"].lower()
    if d["category"] != "whale" or re.search(r"\b(false|not a whale|no whales?|no calls?|maybe|possible|possibly|\?)", t):
        return None
    if not re.search(r"call|whistle|click|echoloc|orca|srkw|bigg|pod|humpback|song", t):
        return None
    s = 2 * bool(re.search(r"good|loud|great|excellent|strong|clear", t)) + bool(re.search(r"call|whistle|song", t))
    return s - 2 * bool(re.search(r"very faint", t)) - bool(re.search(r"scrape|vessel|ship|noise", t)) * 0.5


def segments(node, playlist, at=None):
    """(ts urls, utc of the first sample) covering SECS from `at`, or the newest SECS when at is None."""
    base = "%s/%s/hls/%d/" % (BUCKET, node, playlist)
    t, segs, dur = float(playlist), [], None
    for line in get(base + "live.m3u8").decode().splitlines():
        if line.startswith("#EXTINF:"):
            dur = float(line[8:].split(",")[0])
        elif line and not line.startswith("#") and re.fullmatch(r"live\d+\.ts", line.strip()) and dur:
            segs.append((t, dur, base + line.strip())); t += dur; dur = None
    if not segs:
        raise ValueError("empty playlist")
    if at is None:
        if time.time() - t > STALE_S:
            raise ValueError("stale: newest audio is %d s old" % (time.time() - t))
        at = t - SECS - 1
    pick = [s for s in segs if s[0] + s[1] > at and s[0] < at + SECS + 1]
    if not pick or sum(s[1] for s in pick) < SECS:
        raise ValueError("too little audio around that time")
    return [s[2] for s in pick], max(at, pick[0][0]), max(0.0, at - pick[0][0])


def decode(urls, skip):
    ts = b"".join(get(u) for u in urls)
    p = subprocess.run(["ffmpeg", "-v", "error", "-f", "mpegts", "-i", "pipe:0", "-ss", "%.3f" % skip, "-t", str(SECS),
                        "-ac", "2", "-ar", str(SR), "-f", "f32le", "pipe:1"], input=ts, capture_output=True, timeout=60)
    x = np.frombuffer(p.stdout, "<f4").reshape(-1, 2).T
    if x.shape[1] < (SECS - 4) * SR:
        raise ValueError("decoded only %.1f s" % (x.shape[1] / SR))
    return x


def clean(x, kind):
    """Live: 250 Hz-5 kHz, softer above 1.5 kHz. Whales: 1.65-7.6 kHz, above most cable knocks. The steady hum of each frequency pulled down, cable knocks held; then levelled."""
    from scipy.signal import butter, sosfiltfilt, stft, istft
    from scipy.ndimage import uniform_filter
    x = sosfiltfilt(butter(4, [250, 5000] if kind == "live" else [1650, 7600], "bandpass", fs=SR, output="sos"), x, axis=1).astype(np.float32)   # float32: a third of the memory
    e = 20 * np.log10(np.sqrt((x ** 2).mean(axis=1)) + 1e-12)
    if e.max() < -68:
        raise ValueError("nothing but silence (%.0f dB in band)" % e.max())
    if abs(e[0] - e[1]) > 9:                         # one dead channel: use the live one on both sides
        x = np.stack([x[int(e.argmax())]] * 2)
    f, _, Z = stft(x, SR, nperseg=2048, noverlap=1536)
    P = np.abs(Z).mean(axis=0)
    floor = np.median(P, axis=1, keepdims=True) + 1e-12
    snr = uniform_filter(P, (3, 3)) / floor
    lo = 10 ** ((-14 if kind == "whales" else -7) / 20)   # keep some water: this is a place, not a sample
    G = lo + (1 - lo) * np.clip((snr - 1.6) / 1.8, 0, 1)
    tilt = np.sqrt(np.median(floor) / floor)              # flatten the hum lines, gently
    Z = Z * uniform_filter(G, (3, 5)) * np.clip(tilt, 0.25, 2.0 if kind == "whales" else 1.0)   # live: never brighten, it turns to hiss
    invert = lambda b: istft(b.astype(np.complex64), SR, nperseg=2048, noverlap=1536)[1][:, :x.shape[1]]
    if kind == "live":                               # -8 dB shelf over 1.5-2.8 kHz; a low knock must not dip the wash above it
        high = (0.5 - 0.5 * np.cos(np.pi * np.clip((f - 1500) / 1300, 0, 1))).astype(np.float32)[:, None]
        Z = Z * 10 ** (-8 / 20 * high)
        y = hold_knocks(invert(Z * (1 - high))) + hold_knocks(invert(Z * high))
    else:
        y = hold_knocks(invert(Z))
    y *= 10 ** ((LUFS[kind] - loudness(y)) / 20)
    y = np.tanh(y / 0.3) * 0.3
    k = int(FADE * SR)
    w = np.sin(np.linspace(0, np.pi / 2, k)) ** 2
    y[:, :k] *= w; y[:, -k:] *= w[::-1]
    return y.astype(np.float32)


def hold_knocks(y):
    """10 ms envelope limited to 9 dB over its own median, one block of lookahead and hold."""
    n = SR // 100
    m = y.shape[1] // n
    env = np.sqrt((y[:, :m * n].reshape(2, m, n) ** 2).mean(axis=(0, 2))) + 1e-9
    g = np.minimum(1, 2.8 * np.median(env) / env)
    g = np.minimum.reduce([g, np.roll(g, 1), np.roll(g, -1)])
    return y * np.interp(np.arange(y.shape[1]), (np.arange(m) + 0.5) * n, g).astype(np.float32)


def loudness(y):
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "pipe:0",
                        "-af", "ebur128", "-f", "null", "-"], input=y.T.astype("<f4").tobytes(), capture_output=True, timeout=60)
    v = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", p.stderr.decode())[-1])
    if v < -69:
        raise ValueError("silent after cleaning")
    return v


def _used():
    try:
        return json.load(open(os.path.join(DIR, "used.json")))
    except Exception:
        return []


def prepare(start, window):
    """Fetch and clean one visit. Returns (audio, info) or raises after every candidate failed."""
    try:
        det = detections()
    except Exception as e:
        print("ocean: detections:", e, file=sys.stderr); det = []
    now, errs = time.time(), []
    if window == "B":
        used = _used()
        key = lambda d: "%s-%d" % (d["node"], d["utc"] // 600)
        c = [(whale_score(d), d) for d in det if now - d["utc"] < 36 * 3600]
        c = sorted([x for x in c if x[0] is not None and x[0] > 0 and key(x[1]) not in used],
                   key=lambda x: (-x[0], -x[1]["utc"]))
        for _, d in c[:3]:
            try:
                urls, rec, skip = segments(d["node"], d["playlist"], d["utc"] - 8)
                y = clean(decode(urls, skip), "whales") * WHALE_GAIN
                with open(os.path.join(DIR, "used.json"), "w") as fh:
                    json.dump((used + [key(d)])[-400:], fh)
                return y, {"kind": "whales", "node": d["node"], "place": NODES[d["node"]][1], "recorded_utc": round(rec),
                           "reported_by": "a listener" if d["by"] == "human" else "OrcaHello AI, on Orcasound",
                           "report": d["text"][:160]}
            except Exception as e:
                errs.append("%s: %s" % (d["node"], e))
    near = {}
    for d in det:
        if now - d["utc"] < 1500:
            near.setdefault(d["node"], []).append(d)
    r = rng_for("ocean-node", int(start))
    order = [list(NODES)[i] for i in r.permutation(len(NODES))]
    rank = lambda n: (-any(whale_score(d) is not None for d in near.get(n, [])), any(d["category"] == "vessel" for d in near.get(n, [])))
    for n in sorted(order, key=rank):
        try:
            pl = int(get("%s/%s/latest.txt" % (BUCKET, n)).split()[0])
            urls, rec, skip = segments(n, pl)
            y = clean(decode(urls, skip), "live")
            w = [d for d in near.get(n, []) if whale_score(d) is not None]
            info = {"kind": "live", "node": n, "place": NODES[n][1], "recorded_utc": round(rec)}
            if w:
                info["whales_reported_utc"] = max(d["utc"] for d in w)
                y = y * WHALE_GAIN               # calls are likely in this water too
            return y, info
        except Exception as e:
            errs.append("%s: %s" % (n, e))
    raise ValueError("; ".join(errs)[:600])


_cur = {}        # {"start": sample, "y": float32 (2, n), "info": {...}}
_lock = threading.Lock()


def apply(x, a, start, y):
    """Mix visit y (starting at absolute sample `start`) into x (2, n), whose first sample is `a`."""
    n = x.shape[1]
    lo, hi = max(a, start), min(a + n, start + y.shape[1])
    if hi <= lo:
        return x
    x = x.copy()
    i = np.arange(lo - start, hi - start)
    edge = np.clip(np.minimum(i, y.shape[1] - i) / (FADE * SR), 0, 1)
    duck = 10 ** (DUCK_DB / 20 * np.sin(edge * np.pi / 2) ** 2)
    x[:, lo - a:hi - a] = x[:, lo - a:hi - a] * duck + y[:, lo - start:hi - start]
    return x


def mix(x, t0):
    """Called by the producer for each block (first sample at utc t0). Returns (mixed, now.json entry or None)."""
    with _lock:
        c = dict(_cur)
    if not c:
        return x, None
    a = int(round(t0 * SR)); end = c["start"] + c["y"].shape[1]
    if a + x.shape[1] <= c["start"]:
        return x, None
    if a >= end:
        with _lock:
            _cur.clear()
        threading.Thread(target=_finish, args=(c["start"],), daemon=True).start()
        return x, None
    return apply(x, a, c["start"], c["y"]), {**c["info"], "started_utc": c["start"] // SR, "ends_utc": end // SR,
                                             "credit": CREDIT, "url": "https://www.orcasound.net/"}


def _finish(start):
    f = os.path.join(DIR, "%d.json" % (start // SR))
    try:
        d = json.load(open(f)); d["completed"] = True
        with open(f + ".tmp", "w") as fh:
            json.dump(d, fh)
        os.replace(f + ".tmp", f)
        with open(os.path.join(DIR, "aired.jsonl"), "a") as fh:
            fh.write(json.dumps(d) + "\n")
    except Exception as e:
        print("ocean: finish:", e, file=sys.stderr)


def restore(x, a):
    """For clips: put aired visits back into replayed audio x whose first sample is a. Raises LookupError when a
    visit touched it but its sound is gone or it was cut by a restart."""
    t = a // SR
    for h in (t // 3600 - 1, t // 3600):
        for s, _ in visits(h):
            if s + SECS <= t or s >= t + x.shape[1] / SR + 1:
                continue
            f = os.path.join(DIR, "%d" % s)
            if not os.path.exists(f + ".json"):
                if s * SR >= FIRST() and time.time() - s > KEEP_H * 3600:
                    raise LookupError("a live ocean visit may have aired then and its sound is no longer kept")
                continue                             # nothing aired: before the feature, or every station failed
            if not json.load(open(f + ".json")).get("completed"):
                raise LookupError("a restart cut the live ocean visit that aired then")
            x = apply(x, a, s * SR, np.load(f + ".npy").astype(np.float32) / 32767)
    return x


def FIRST():
    try:
        return int(open(os.path.join(DIR, "first_sample")).read())
    except Exception:
        return 1 << 62


def _prune():
    for f in os.listdir(DIR):
        m = re.fullmatch(r"(\d{9,11})\.(npy|json)", f)
        if m and time.time() - int(m.group(1)) > KEEP_H * 3600:
            os.remove(os.path.join(DIR, f))


def prepare_loop():
    """The errata-radio-ocean service: fetch and clean each visit shortly before it airs, apart from the broadcast
    process, and leave <start>.npy + <start>.json for it."""
    os.makedirs(DIR, exist_ok=True)
    done = set()
    while True:
        try:
            now = time.time()
            for s, w in visits(int(now // 3600)) + visits(int(now // 3600) + 1):
                if s in done or not 15 < s - now < 50:
                    continue
                done.add(s)
                y, info = prepare(s, w)
                if s - time.time() < 6:
                    print("ocean: prepared too late, skipped", s, flush=True); continue
                np.save(os.path.join(DIR, "%d.npy" % s), np.round(y * 32767).astype("<i2"))   # the mix uses exactly this
                f = os.path.join(DIR, "%d.json" % s)
                with open(f + ".tmp", "w") as fh:
                    json.dump({"start_utc": s, "window": w, **info, "completed": False}, fh)
                os.replace(f + ".tmp", f)
                if FIRST() == 1 << 62:
                    with open(os.path.join(DIR, "first_sample"), "w") as fh:
                        fh.write(str(s * SR))
                print("ocean:", json.dumps({"start": s, **info}), flush=True)
                _prune()
        except Exception as e:
            print("ocean: no visit:", e, flush=True)
        time.sleep(3)


def _loader():
    """In the broadcast process: pick up a prepared visit (also after a restart in the middle of one)."""
    last = None
    while True:
        try:
            now = time.time()
            for s, _ in visits(int(now // 3600)) + visits(int(now // 3600) + 1):
                f = os.path.join(DIR, "%d" % s)
                if s == last or not -SECS + 5 < s - now < 40 or not os.path.exists(f + ".json"):
                    continue
                d = json.load(open(f + ".json"))
                y = np.load(f + ".npy").astype(np.float32) / 32767
                with _lock:
                    _cur.clear()
                    _cur.update({"start": s * SR, "y": y, "info": {k: v for k, v in d.items() if k in PUBLIC}})
                last = s
        except Exception as e:
            print("ocean: load:", e, file=sys.stderr)
        time.sleep(1.5)


PUBLIC = ("kind", "node", "place", "recorded_utc", "reported_by", "whales_reported_utc")   # not the free-text report


def start():
    if ON:
        os.makedirs(DIR, exist_ok=True)
        threading.Thread(target=_loader, daemon=True).start()


if __name__ == "__main__":
    prepare_loop()
