"""Warm sound (29.12): what Longwave's instruments are made of from hour synth.WARM_FROM. The score does not change:
same chords, tunes, programmes and silences. Under it, instead of bare sine partials:
- pads: each chord note is two takes, left and right, of a modelled analogue voice (drifting oscillators, saturating
  ladder filter) through an ensemble chorus, with a dark layer an octave lower;
- quiet strings bowing inside the chord, a double bass under the root, and piano, harp, viola, cello and flute for the
  tune and the figures: real notes from VSCO 2 Community Edition (CC0), built into data/warm/ by warm_bank.py;
- a hall of sixteen slowly moving delay lines instead of one fixed impulse response.
Everything is a pure function of (hour, slot) or of the clock, so replay and restarts still give the same music."""
import ctypes, hashlib, json, math, os, subprocess, threading
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.signal import butter, sosfilt, resample_poly

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "warm")
RS = 22050                                   # notes are made at half rate; nothing here lives above 9 kHz
P = ctypes.POINTER(ctypes.c_double)
_lib = None


def lib():
    global _lib
    if _lib is None:
        src = open(os.path.join(HERE, "warm.c"), "rb").read()
        so = os.path.join(DATA, "warm-%s.so" % hashlib.sha256(src).hexdigest()[:12])
        if not os.path.exists(so):
            tmp = "%s.%d" % (so, os.getpid())
            subprocess.run(["gcc", "-O3", "-march=native", "-ffast-math", "-shared", "-fPIC", "-o", tmp,
                            os.path.join(HERE, "warm.c"), "-lm"], check=True)
            os.replace(tmp, so)
        _lib = ctypes.CDLL(so)
    return _lib


def bank():
    global _bank
    try:
        return _bank
    except NameError:
        d = json.load(open(os.path.join(DATA, "bank.json"))); by = {}
        for z in d["notes"]:
            z["x"] = np.load(os.path.join(DATA, z["f"]), mmap_mode="r"); by.setdefault((z["inst"], z["dyn"]), []).append(z)
        _bank = (by, d["sha256"])
        return _bank


def digest():
    """what replay has to match: this file, the C loops and the recordings"""
    h = hashlib.sha256()
    for f in ("warm.py", "warm.c"):
        h.update(open(os.path.join(HERE, f), "rb").read())
    h.update(bank()[1].encode())
    return h.hexdigest()


def _p(a):
    return a.ctypes.data_as(P)


def hz(m):
    return 440 * 2 ** ((np.asarray(m, float) - 69) / 12)


def bq(x, f, kind="low", o=2):
    return sosfilt(butter(o, np.asarray(f) / (RS / 2), kind, output="sos"), x, axis=0)


def ctl(n):
    """control clock: one tick every 64 samples, two spare"""
    return np.arange(0, n + 128, 64) / RS


def slow(t, rate, r):
    """smooth random wander at the times t, unit variance at its knots, `rate` knots a second"""
    k = int(t[-1] * rate) + 5
    return CubicSpline(np.arange(k), r.standard_normal(k))(t * rate)


def env(n, a, rel):
    e = np.ones(n); a = max(8, min(int(a * RS), n // 2)); q = max(8, min(int(rel * RS), n // 2))
    e[:a] = np.sin(np.linspace(0, np.pi / 2, a)) ** 2; e[-q:] *= np.cos(np.linspace(0, np.pi / 2, q)) ** 2
    return e


def pan(x, p):
    return np.stack([x * math.cos((p + 1) * math.pi / 4), x * math.sin((p + 1) * math.pi / 4)], 1) * 1.41


def add(buf, x, at):
    i = max(0, int(at * RS)); n = min(len(x), len(buf) - i)
    if n > 0:
        buf[i:i + n] += x[:n]


def smp(inst, m, d, r, a=.004, rel=.8, dyn=1, cents=3):
    """one recorded note at pitch m for d seconds (or as long as the recording lasts)"""
    q = bank()[0][(inst, dyn)]
    dist = np.array([abs(z["m"] - m) for z in q]); z = q[int(r.choice(np.flatnonzero(dist <= dist.min() + .3)))]
    x = z["x"]; n = int(d * RS); rt = 2 ** ((m - z["m"] + r.normal(0, cents) / 100) / 12)
    v = rt * 2 ** (.03 * slow(ctl(n), 1.5, r) / 12)                # hand and bow are never dead steady
    y = np.zeros((n, 2)); D = ctypes.c_double; play = lib().play; play.restype = ctypes.c_long
    n = play(x.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)), ctypes.c_long(len(x)), _p(v), D(z["scale"]), ctypes.c_long(n), _p(y))
    return y[:n] * env(n, a, rel)[:, None]


def syn(m, n, r, fc, peak, fa, fd, res=.3, det=7, mix=.5, sub=.3, drive=.9):
    """a held analogue note, no amplitude envelope: the filter opens over fa seconds and closes over fd"""
    t = ctl(n)
    f1 = hz(m + (r.normal(0, 2) + 3.2 * slow(t, .45, r)) / 100)
    f2 = hz(m + (det + r.normal(0, 1.5) + 3.2 * slow(t, .5, r)) / 100)
    e = np.minimum(t / fa, 1) ** 1.4 * np.where(t < fa, 1, np.exp(-(t - fa) / fd))
    cut = (fc + (peak - fc) * e) * 2 ** (.22 * slow(t, .3, r) + r.normal(0, .08)) * 2 ** ((m - 60) / 36)
    cut = np.clip(cut, 40, 8000)
    pw = .5 + .22 * np.sin(2 * np.pi * (r.uniform(.05, .2) * t + r.random()))
    am = 1 + .05 * slow(t, 1.1, r)
    nz = r.standard_normal(n) * .012; y = np.zeros(n); D = ctypes.c_double
    lib().voice(_p(f1), _p(f2), _p(pw), _p(cut), _p(am), _p(nz), ctypes.c_long(n), D(RS), D(res), D(mix), D(sub), D(drive),
                D(r.random()), D(r.random()), _p(y))
    return y


def rd(x, dl):
    n = len(x); p = np.clip(np.arange(n) - dl * RS, 0, n - 2); i = p.astype(int); f = p - i
    return x[i] * (1 - f) + x[i + 1] * f


def chorus(x):
    t = np.arange(len(x)) / RS; tri = 2 * np.abs(2 * ((.51 * t) % 1) - 1) - 1; w = bq(x, 7500)
    return np.stack([x[:, 0] * .75 + .65 * rd(w[:, 0], .0037 + .0017 * tri),
                     x[:, 1] * .75 + .65 * rd(w[:, 1], .0037 - .0017 * tri)], 1)


def level(x, target):
    """scale to an RMS over the whole slot, so one bright chord cannot jump out"""
    return x * (target / (math.sqrt(float((x ** 2).mean())) + 1e-12))


def pad(key, notes, bass, L, n, bright, arc, light, strings):
    """The held part of one slot, stereo at RS, n samples, before the crossfade envelope. key seeds it."""
    from synth import rng_for
    r = rng_for("warm", *key)
    fc = 260 + 330 * bright; peak = 620 + 1500 * bright * (.35 + .65 * arc) + 500 * light * arc
    x = np.zeros((n, 2)); deep = np.zeros((n, 2)); st = np.zeros((n, 2)); lo = np.zeros((n, 2))
    for j, m in enumerate(notes):
        for s in (-1, 1):                    # every note is played twice, left and right
            x += pan(syn(m, n, r, fc, peak, L * r.uniform(.45, .75), L * .8, det=8, mix=.55, sub=.12), s * (.6 + .1 * j))
    for m in notes[:2]:
        deep += pan(syn(m - 12, n, r, 130, 330, L * .6, L, res=.2, det=5, mix=.3, sub=.5), r.uniform(-.5, .5))
    # one desk of strings inside the chord; bows change at their own times
    for inst, m, g in (("cello", notes[0], 1.0), ("viola", notes[1], .8), ("violin", max(55, notes[3]), .55 + .3 * light)):
        t = r.uniform(0, 1.5)
        while t < n / RS - 1:
            d = r.uniform(4.5, 7.5)
            y = smp(inst, m, d + 1.8, r, a=1.7, rel=1.8)
            add(st, y * g * r.uniform(.8, 1.05), t); t += max(2.0, len(y) / RS - 1.8)
    t = 0.0
    while t < n / RS - 1:
        y = smp("bass", bass, 8.5, r, a=.9, rel=2.2); add(lo, pan(y.mean(1), 0) * .8, t); t += max(2.5, len(y) / RS - 2.2)
    lo += pan(syn(bass, n, r, 95, 300, L * .4, L, res=.25, det=3, mix=.2, sub=.7), 0)
    x = bq(chorus(x), 110, "high"); st = bq(bq(st, 4600, "low", 1), 130, "high")
    lift = .72 + .5 * arc
    return level(x, .062 * lift) + level(bq(deep, [90, 700], "band", 1), .018) + level(st, .044 * strings * lift) \
        + level(bq(lo, 900), .022)


class Prefetch:
    """Pads take a second or so to make; the next slot's is prepared on a thread long before it is due. The last few are
    kept, so a station that restarts its renderer does not have to make them again and fall behind once more."""

    def __init__(self, keep=6):
        self.pool, self.jobs, self.lock, self.keep = ThreadPoolExecutor(3), {}, threading.Lock(), keep

    def ask(self, *a):
        with self.lock:
            if a not in self.jobs:
                self.jobs[a] = self.pool.submit(lambda: pad(*a).astype(np.float32))
                for k in list(self.jobs)[:-self.keep]:
                    self.jobs.pop(k)
            return self.jobs[a]

    def take(self, *a):
        return self.ask(*a).result()


PADS = Prefetch()


def up(x):
    """RS frames x 2 -> 44100, channels first, as the mixer wants it"""
    return resample_poly(x, 2, 1, axis=0).T


# who sings the tune in each programme: (instrument, transposition, level) and the piano touch under it
LEAD = {"deep-night": [("cello", -12, .9), ("piano", -12, .8)], "before-dawn": [("viola", -12, .8), ("piano", 0, .8)],
        "dawn": [("flute", 0, .5), ("piano", -12, .8)], "morning": [("piano", 0, 1.0), ("violin", 0, .3)],
        "noon": [("piano", 0, 1.0), ("harp", 0, .55)], "afternoon": [("viola", 0, .5), ("piano", -12, .9)],
        "dusk": [("cello", -12, .9), ("piano", 0, .7)], "night": [("piano", 0, .9), ("piano", -12, .6)]}
STRUCK = ("piano", "harp")
# dB on the tune so it stands clear of the richer bed (tests/warm_levels.py: it sank below it in three programmes)
TUNE_DB = {"deep-night": 7, "before-dawn": 5, "dawn": 8, "morning": 0, "noon": -3, "afternoon": 8, "dusk": 7, "night": 5}


def tune(daypart, m, secs, r):
    out = np.zeros((int((max(secs, 0) + 4.6) * RS), 2))
    for inst, tr, g in LEAD[daypart]:
        if inst in STRUCK:                   # let the string ring past the written length
            y = smp(inst, m + tr, secs + 4, r, rel=3.0, dyn=0 if inst == "harp" else 1)
        else:
            y = smp(inst, m + tr, secs + 1.0, r, a=.22, rel=1.0)
        add(out, y * g, r.uniform(.002, .02))
    return up(bq(out, 5200, "low", 1)) * 10 ** (TUNE_DB[daypart] / 20)


def figure(daypart, m, r):
    """one note of the broken chord"""
    harp = daypart in ("dawn", "morning", "noon", "afternoon")
    y = smp("harp", m, 4.0, r, rel=2.2, dyn=0) if harp else smp("piano", m, 5.0, r, rel=3.0)
    p = r.uniform(-.5, .5)
    return up(y * np.array([1 - p, 1 + p]))


def glint(m, r):
    """where the FM bell was: a high felt-piano note, soft and far to one side"""
    p = r.uniform(-.7, .7)
    return up(bq(smp("piano", m, 6.0, r, a=.012, rel=3.5), 4200, "low", 1) * np.array([1 - p, 1 + p]))


class Hall:
    L = np.array([1423, 1637, 1811, 1987, 2203, 2411, 2633, 2851, 3049, 3299, 3511, 3739, 3989, 4211, 4447, 4691], float) * 1.24
    DEPTH, PRE = 20.0, 1500
    M = int(4691 * 1.24 + 40)

    def __init__(self):
        r = np.random.default_rng(29)
        self.rate, self.ph = r.uniform(.08, .45, 16), r.uniform(0, 6.28, 16)
        self.ap = np.array([142, 379, 107, 277], dtype=np.int64)
        self.reset(); self.gains = {}

    def reset(self):
        self.buf, self.ab = np.zeros((16, self.M)), np.zeros((8, 2048)); self.st, self.hp = np.zeros(16), np.zeros(16)
        self.pre = np.zeros((2, self.PRE))

    def _run(self, x, i0, rt, damp):
        x = np.ascontiguousarray(x.T, dtype=float); y = np.zeros_like(x); D = ctypes.c_double
        g = 10 ** (-3 * self.L / 44100 / rt)
        lib().hall(_p(x), ctypes.c_long(len(x)), ctypes.c_longlong(i0), D(44100), _p(self.L), _p(g), D(damp),
                   _p(self.rate), _p(self.ph), D(self.DEPTH), self.ap.ctypes.data_as(ctypes.POINTER(ctypes.c_int64)),
                   _p(self.buf), ctypes.c_long(self.M), _p(self.ab), _p(self.st), _p(self.hp), _p(y))
        return y.T

    def gain(self, rt, damp):
        """the old room's impulse response had energy 0.81 a channel; give this one the same"""
        k = (rt, damp)
        if k not in self.gains:
            h = Hall.__new__(Hall); h.__dict__.update(rate=self.rate, ph=self.ph, ap=self.ap, gains={}); h.reset()
            x = np.zeros((2, 44100 * 8)); x[:, 0] = 1
            self.gains[k] = .9 / math.sqrt(float((h._run(x, 0, rt, damp) ** 2).sum()) / 2)
        return self.gains[k]

    def __call__(self, x, i0, rt, damp=.34):
        z = np.concatenate([self.pre, x], axis=1); self.pre = z[:, x.shape[1]:]
        return self._run(z[:, :x.shape[1]], i0, rt, damp) * self.gain(rt, damp)
