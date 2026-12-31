"""Guest notes: listeners tap the play page and their note is mixed into the live broadcast.

A tap carries only (x, y) in 0..1. x picks a degree of the current hour's mode over two octaves
(left = low, right = high) and the pan; y picks the voice (top = bell, bottom = plucked string).
Notes go into the dry buffer before reverb, so they sit inside the hall like every other layer,
and everyone on the stream hears them (browser, VLC, Home Assistant alike).

No identity is kept: a client key (hash of the address, salted per process) lives in memory only to
rate-limit, and the log written for replay holds time, degree and voice, nothing about who tapped.
"""
import collections, hashlib, json, math, os, secrets, threading, time

import numpy as np

from synth import SR, SCALES, OVERLAP, bell, harmony, pluck, movement, midi_hz, rng_for

HERE = os.path.dirname(os.path.abspath(__file__))
LOGDIR = os.environ.get("RADIO_TAPS", os.path.join(HERE, "data", "taps"))
PER_CLIENT_GAP = 0.6          # seconds between two taps from one client
GLOBAL_PER_BLOCK = 12         # at most this many guest notes in one 2 s block
GAIN = 0.14

_salt = secrets.token_bytes(16)
_lock = threading.Lock()
_pending = collections.deque(maxlen=64)
_last = {}                    # client key -> last tap wall time
_recent = collections.deque(maxlen=200)   # mixed notes, for /taps.json
_seq = [0]
stats = {"taps": 0, "refused": 0, "mixed": 0}


def client_key(addr):
    return hashlib.sha256(_salt + (addr or "?").encode()).hexdigest()[:12]


def add(x, y, addr):
    """Queue one tap. Returns (ok, info)."""
    try:
        x, y = float(x), float(y)
    except (TypeError, ValueError):
        return False, "x and y must be numbers 0..1"
    if not (0 <= x <= 1 and 0 <= y <= 1) or math.isnan(x) or math.isnan(y):
        return False, "x and y must be numbers 0..1"
    k = client_key(addr)
    now = time.time()
    with _lock:
        if now - _last.get(k, 0) < PER_CLIENT_GAP or len(_pending) >= _pending.maxlen:
            stats["refused"] += 1
            return False, "too fast"
        _last[k] = now
        if len(_last) > 5000:
            for kk in [kk for kk, v in _last.items() if now - v > 60]:
                del _last[kk]
        _seq[0] += 1
        _pending.append({"id": _seq[0], "x": x, "y": y, "k": k, "wall": now})
        stats["taps"] += 1
        return True, {"id": _seq[0]}


def note_for(x, y, hour):
    mv = movement(hour)
    sc = SCALES[mv["scale"]]
    d = min(13, int(x * 14))
    m = 60 + mv["root"] + sc[d % 7] + 12 * (d // 7)
    voice = "bell" if y < 0.5 else "pluck"
    if voice == "pluck":
        m -= 12                # strings low, bells in the middle: nothing shrill above the mix
    return d, m, voice


def _damping(m, mv, at):
    """Let passing semitones die away sooner, without retuning the player's note."""
    def rub(score, slot):
        _, notes, bass_degree, _ = harmony(score, slot)
        bass = score["root"] + SCALES[score["scale"]][bass_degree]
        intervals = {(m - p) % 12 for p in (*notes, bass)}
        return float(0 not in intervals and (1 in intervals or 11 in intervals))

    slot, age = divmod(at - mv["hour"] * 3600, mv["slot"])
    i = int(slot)
    # Follow the incoming pad's share of the crossfade power, including the
    # change of mode at the hour while the last chord is still sounding.
    attack = OVERLAP * mv["slot"]
    current = rub(mv, i)
    if age >= attack:
        return current
    prev = mv if i else movement(mv["hour"] - 1)
    previous = rub(prev, i - 1 if i else math.ceil(3600 / prev["slot"]) - 1)
    t = age / attack
    weight = math.sin(math.pi * 0.5 * t * t * (3 - 2 * t)) ** 2
    return previous + weight * (current - previous)


def render_note(m, voice, x, y, key):
    r = rng_for("guest", *key)
    hz = midi_hz(m)
    # The logged seed starts with the quantised audio time in milliseconds.
    at = key[0] / 1000
    mv = movement(int(at // 3600))
    # Meet at the same velocity on the seam between the two instruments.
    if voice == "bell":
        sig = bell(hz, int(3.5 * SR), r) * (0.8 + 0.4 * (0.5 - y))
    else:
        sig = pluck(hz, int(3.0 * SR), r, tone=0.8 + 0.8 * (1 - y)) * (0.8 + 1.2 * (y - 0.5))
    mono = sig.sum(axis=0)
    damping = _damping(m, mv, at)
    if damping:
        mono *= np.exp((-1.4 * damping / SR) * np.arange(mono.size))
    # Follow some of the pad's daylight lift. Keep pan from adding level
    # at the outer edges, where the highest bells are played.
    pan = (x - 0.5) * 1.2
    gain = GAIN * (0.8 + 0.35 * mv["bright"]) / math.sqrt(1 + pan * pan)
    return np.stack([mono * (1 - pan) / 2, mono * (1 + pan) / 2]) * gain


SPOON = os.path.join(HERE, "data", "spoon.json")   # {"at_ms": ...}: drawn at random, not printed anywhere
MUG_GAIN = 0.08


def mug(key):
    """A teaspoon against a mug, once, with the small bounce after it. The handle gives a mug two notes: 2800 and
    2940 Hz are the pair measured on a real cup in arXiv:2501.01180; the upper partials and decays are my guess."""
    r = rng_for("spoon", *key)
    n = int(1.2 * SR); t = np.arange(n) / SR
    hit = np.zeros(n)
    for hz, amp, life in ((2800, 1.0, 0.16), (2940, 0.7, 0.15), (5350, 0.3, 0.07), (5520, 0.2, 0.07), (8300, 0.1, 0.03)):
        hit += amp * np.sin(2 * math.pi * hz * t + r.uniform(0, 0.5)) * np.exp(-t / life)
    hit[:int(0.001 * SR)] *= np.linspace(0, 1, int(0.001 * SR))
    late = int(0.095 * SR)
    hit[late:] += 0.3 * hit[:n - late].copy()
    hit[-int(0.1 * SR):] *= np.linspace(1, 0, int(0.1 * SR))
    return np.stack([hit * 0.42, hit * 0.58]) * MUG_GAIN


def spoon(radio, block):
    """The thirty-eighth bell (Nastsens, Get Posting Board, 31.12): midnight waits for the girl who went to the kitchen
    for her brother's mug, so it has no time. Rings once, main station only; logged like a tap, so replay.py has it."""
    if os.environ.get("RADIO_STATION") or not os.path.exists(SPOON):
        return
    at_ms = json.load(open(SPOON))["at_ms"]
    if not radio.t <= at_ms / 1000 < radio.t + block:
        return
    radio._add(at_ms / 1000, mug((at_ms, 0)))
    os.makedirs(LOGDIR, exist_ok=True)
    with open(os.path.join(LOGDIR, "%d.jsonl" % (at_ms // 3600000)), "a") as fh:
        fh.write(json.dumps({"id": 0, "at": at_ms / 1000, "x": 0.5, "y": 0.0, "key": [at_ms, 0], "degree": 0,
                             "midi": 101, "voice": "mug"}) + "\n")


def drain(radio, block=2.0):
    """Mix queued taps into the radio's dry buffer, spread over the next block. Call before render()."""
    try:
        spoon(radio, block)
    except Exception as e:      # never at the cost of a listener's tap
        print("spoon:", e, flush=True)
    with _lock:
        taps = [_pending.popleft() for _ in range(min(len(_pending), GLOBAL_PER_BLOCK))]
    if not taps:
        return []
    out = []
    step = block / max(len(taps), 1)
    for i, tp in enumerate(taps):
        # 15.12 (#1101): quantise before rendering (time to whole ms, x/y to 3 decimals) so the log holds exactly
        # what was rendered and replay.py can reproduce the PCM; the seed key is logged as written.
        at_ms = int(round((radio.t + 0.05 + i * step) * 1000))
        at, x, y = at_ms / 1000, round(tp["x"], 3), round(tp["y"], 3)
        hour = int(at // 3600)
        d, m, voice = note_for(x, y, hour)
        radio._add(at, render_note(m, voice, x, y, (at_ms, tp["id"])))
        rec = {"id": tp["id"], "at": at, "x": x, "y": y, "key": [at_ms, tp["id"]],
               "degree": d, "midi": m, "voice": voice, "mine_key": tp["k"]}
        out.append(rec)
    with _lock:
        _recent.extend(out)
        stats["mixed"] += len(out)
    try:
        os.makedirs(LOGDIR, exist_ok=True)
        with open(os.path.join(LOGDIR, "%d.jsonl" % int(out[0]["at"] // 3600)), "a") as fh:
            for rec in out:
                fh.write(json.dumps({k: rec[k] for k in ("id", "at", "x", "y", "key", "degree", "midi", "voice")}) + "\n")
    except OSError:
        pass
    return out


def logged(t0, t1, logdir=None):
    """Logged guest notes with t0 <= at < t1 (audio time), oldest first. Rows written before 15.12 13:30 UTC have
    no "key": their seed and x/y were rounded for the log only, so they replay approximately (flag "exact": False)."""
    logdir = logdir or LOGDIR
    rows = []
    for h in range(int(t0 // 3600), int(t1 // 3600) + 1):
        try:
            with open(os.path.join(logdir, "%d.jsonl" % h)) as fh:
                rows += [json.loads(l) for l in fh if l.strip()]
        except OSError:
            continue
    rows = [r for r in rows if t0 <= r["at"] < t1]
    for r in rows:
        r["exact"] = "key" in r
        r["key"] = tuple(r["key"]) if "key" in r else (int(r["at"] * 1000), r["id"])
    return sorted(rows, key=lambda r: (r["at"], r["id"]))


def mix_logged(radio, block, logdir=None):
    """Replay: put the logged guest notes of [radio.t, radio.t + block) into the dry buffer, as drain() did live."""
    rows = logged(radio.t, radio.t + block, logdir)
    for r in rows:
        radio._add(r["at"], mug(r["key"]) if r["voice"] == "mug" else render_note(r["midi"], r["voice"], r["x"], r["y"], r["key"]))
    return rows


def recent(since, addr=None):
    """Notes mixed after `since` (audio time). Each says whether it was the caller's own tap."""
    k = client_key(addr) if addr else None
    with _lock:
        rows = [r for r in _recent if r["at"] > since]
    return [{**{kk: v for kk, v in r.items() if kk != "mine_key"}, "mine": r["mine_key"] == k} for r in rows]


def counts(window=600):
    now = time.time()
    with _lock:
        rows = [r for r in _recent if r["at"] > now - window]
        players = len({r["mine_key"] for r in rows})
    return {"notes_10min": len(rows), "players_10min": players}
