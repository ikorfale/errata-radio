"""errata radio: procedural ambient synth. Deterministic in UTC time: the music at second t
depends only on t (seeded per chord slot), so a restart resumes the same piece.
Each UTC hour is a 'movement' with its own scale, root, tempo of change, timbre and reverb."""
import numpy as np, hashlib, math
from scipy.signal import oaconvolve

SR = 44100
NAMES = ["Low Tide", "Glass Orchard", "Night Ferry", "Salt Lamp", "Slow Comet", "Paper Lantern",
         "Quiet Harbour", "Moss Clock", "Far Signal", "Snow Relay", "Amber Drift", "Hollow Bell",
         "Cloud Archive", "Tin Moon", "Soft Static", "Deep Field", "Pale Engine", "Rain Ledger",
         "Silver Dust", "Long Corridor", "Warm Vacuum", "Lighthouse", "Still Water", "Errata Dawn"]
SCALES = {"dorian": [0, 2, 3, 5, 7, 9, 10], "lydian": [0, 2, 4, 6, 7, 9, 11], "aeolian": [0, 2, 3, 5, 7, 8, 10],
          "mixolydian": [0, 2, 4, 5, 7, 9, 10], "ionian": [0, 2, 4, 5, 7, 9, 11], "phrygian": [0, 1, 3, 5, 7, 8, 10]}
NOTE = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


def rng_for(*key):
    h = hashlib.sha256(("errata-radio|" + "|".join(map(str, key))).encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "little"))


def movement(hour):
    """hour = integer UTC hours since epoch."""
    r = rng_for("mv", hour)
    scale = list(SCALES)[r.integers(len(SCALES))]
    root = int(r.integers(0, 12))
    hod = hour % 24
    # night hours: darker, slower; day: brighter
    day = 0.5 - 0.5 * math.cos(2 * math.pi * (hod - 3) / 24)
    return {"hour": hour, "name": NAMES[(hour * 7) % len(NAMES)], "scale": scale, "root": root,
            "key": f"{NOTE[root]} {scale}", "slot": float(r.uniform(14, 26) * (1.25 - 0.4 * day)),
            "bright": float(0.25 + 0.6 * day * r.uniform(0.7, 1.0)), "bell_rate": float(r.uniform(0.08, 0.35)),
            "detune": float(r.uniform(0.002, 0.008)), "rev": float(r.uniform(2.5, 6.0)),
            "noise": float(r.uniform(0.0, 0.05)), "wave": float(r.uniform(0, 1))}


def midi_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def env(n, a, rel):
    e = np.ones(n)
    na, nr = int(a * SR), int(rel * SR)
    na, nr = min(na, n // 2), min(nr, n // 2)
    e[:na] = np.sin(np.linspace(0, np.pi / 2, na)) ** 2
    e[n - nr:] = np.cos(np.linspace(0, np.pi / 2, nr)) ** 2
    return e


def lp1(x, a):
    """one-pole low-pass, vectorised via cumulative form is unstable; use scipy lfilter."""
    from scipy.signal import lfilter
    return lfilter([1 - a], [1, -a], x, axis=-1)


def pad_voice(hz, n, mv, r):
    t = np.arange(n) / SR
    out = np.zeros((2, n))
    for k, d in enumerate((-mv["detune"], 0.0, mv["detune"])):
        f = hz * (1 + d)
        ph = r.uniform(0, 2 * np.pi)
        s = np.sin(2 * np.pi * f * t + ph)
        # soft harmonics -> warmer, 'wave' blends toward a rounded saw
        s += mv["wave"] * (0.35 * np.sin(4 * np.pi * f * t + ph) + 0.15 * np.sin(6 * np.pi * f * t + ph))
        pan = (k - 1) * 0.6
        out[0] += s * (1 - pan) / 2
        out[1] += s * (1 + pan) / 2
    lfo = 1 + 0.15 * np.sin(2 * np.pi * r.uniform(0.03, 0.12) * t + r.uniform(0, 6))
    return out * lfo


def bell(hz, n, r):
    t = np.arange(n) / SR
    ratio = r.choice([1.4, 2.0, 3.5, 2.76])
    idx = 2.5 * np.exp(-t * 3)
    s = np.sin(2 * np.pi * hz * t + idx * np.sin(2 * np.pi * hz * ratio * t)) * np.exp(-t * r.uniform(0.8, 1.8))
    s[: int(0.004 * SR)] *= np.linspace(0, 1, int(0.004 * SR))
    pan = r.uniform(-0.7, 0.7)
    return np.stack([s * (1 - pan) / 2, s * (1 + pan) / 2])


def chord_for(mv, slot_idx):
    r = rng_for("ch", mv["hour"], slot_idx)
    sc = SCALES[mv["scale"]]
    deg = int(r.choice([0, 0, 3, 4, 5, 1, 2, 6]))
    shape = [0, 2, 4, 6] if r.random() < 0.6 else [0, 2, 4, 8]
    notes = []
    for s in shape:
        d = deg + s
        notes.append(48 + mv["root"] + sc[d % 7] + 12 * (d // 7))
    return deg, notes


class Radio:
    """Renders audio in blocks. Events are scheduled by absolute UTC time and written whole into
    a future buffer, so long tails overlap naturally."""

    def __init__(self, t0):
        self.t = float(t0)              # absolute time of the next sample to emit
        self.buf = np.zeros((2, SR * 90))
        self.done_slots = set()
        self.done_bells = set()
        self.rev_tail = np.zeros((2, 0))
        self.ir_key = None
        self.now = {}
        self.wind_state = np.zeros(2)

    def _ir(self, secs):
        key = round(secs, 1)
        if self.ir_key != key:
            r = rng_for("ir", key)
            n = int(secs * SR)
            tt = np.arange(n) / SR
            dec = np.exp(-tt * 6.9 / secs)
            ir = r.standard_normal((2, n)) * dec
            ir = lp1(ir, 0.6)
            ir /= np.sqrt((ir ** 2).sum(axis=1, keepdims=True))
            self.ir, self.ir_key = ir * 0.9, key
        return self.ir

    def _add(self, at, sig):
        off = int(round((at - self.t) * SR))
        if off < 0:
            sig = sig[:, -off:]
            off = 0
        end = min(off + sig.shape[1], self.buf.shape[1])
        if end > off:
            self.buf[:, off:end] += sig[:, : end - off]

    def _schedule(self, until):
        # chord slots within each hour
        h0 = int(self.t // 3600) - 1
        for hour in range(h0, int(until // 3600) + 1):
            mv = movement(hour)
            L = mv["slot"]
            nslots = int(math.ceil(3600 / L))
            first = max(0, int((self.t - 40 - hour * 3600) // L))
            for i in range(first, nslots):
                st = hour * 3600 + i * L
                if st > until:
                    break
                if (hour, i) in self.done_slots or st + L * 1.6 < self.t:
                    continue
                self.done_slots.add((hour, i))
                r = rng_for("pad", hour, i)
                deg, notes = chord_for(mv, i)
                n = int(L * 1.7 * SR)
                e = env(n, L * 0.45, L * 0.7)
                sig = np.zeros((2, n))
                for m in notes:
                    sig += pad_voice(midi_hz(m), n, mv, r) * 0.055
                bass = 36 + mv["root"] + SCALES[mv["scale"]][deg % 7]
                tt = np.arange(n) / SR
                b = np.sin(2 * np.pi * midi_hz(bass) * tt) * 0.09
                sig += np.stack([b, b])
                cut = 0.995 - 0.06 * mv["bright"]
                sig = lp1(sig, cut) * e * (1.5 + 2.5 * mv["bright"])
                self._add(st, sig)
                # bells over this slot: sparse, from chord + scale tones an octave up
                nb = r.poisson(mv["bell_rate"] * L)
                sc = SCALES[mv["scale"]]
                for j in range(nb):
                    bt = st + r.uniform(0, L)
                    d = int(r.integers(0, 10))
                    m = 72 + mv["root"] + sc[d % 7] + 12 * (d // 7)
                    self._add(bt, bell(midi_hz(m), int(4 * SR), r) * r.uniform(0.04, 0.09))
                self.done_slots = {k for k in self.done_slots if k[0] >= hour - 1}

    def render(self, secs=2.0):
        n = int(secs * SR)
        self._schedule(self.t + secs + 2)
        out = self.buf[:, :n].copy()
        self.buf = np.roll(self.buf, -n, axis=1)
        self.buf[:, -n:] = 0
        mv = movement(int(self.t // 3600))
        # wind / tape-hiss texture
        r = rng_for("noise", int(self.t))
        nz = r.standard_normal((2, n)) * mv["noise"]
        from scipy.signal import lfilter
        nz, self.wind_state = lfilter([0.02], [1, -0.98], nz, axis=1, zi=self.wind_state[:, None])[0], \
            lfilter([0.02], [1, -0.98], nz, axis=1, zi=self.wind_state[:, None])[1][:, 0]
        out += nz
        # reverb (overlap-add with carried tail)
        ir = self._ir(mv["rev"])
        wet = np.stack([oaconvolve(out[c], ir[c]) for c in range(2)])
        if self.rev_tail.shape[1]:
            k = min(self.rev_tail.shape[1], wet.shape[1])
            wet[:, :k] += self.rev_tail[:, :k]
            if self.rev_tail.shape[1] > k:
                wet = np.concatenate([wet, self.rev_tail[:, k:]], axis=1)
        self.rev_tail = wet[:, n:]
        mix = 0.55 * out + 0.45 * wet[:, :n]
        mix = np.tanh(mix * 1.2) * 0.8
        ch = chord_for(mv, int((self.t - mv["hour"] * 3600) // mv["slot"]))[1]
        self.now = {"t": self.t, "movement": mv["name"], "key": mv["key"], "chord": [NOTE[m % 12] for m in ch],
                    "slot_seconds": round(mv["slot"], 1), "reverb_seconds": round(mv["rev"], 1),
                    "brightness": round(mv["bright"], 2), "next_movement_utc": (mv["hour"] + 1) * 3600}
        self.t += secs
        return mix
