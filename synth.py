"""errata radio: procedural ambient synth. Deterministic in UTC time: the music at second t
depends only on t (seeded per chord slot), so a restart resumes the same piece.
Each UTC hour is a 'movement' with its own scale, root, tempo of change, timbre and reverb."""
import numpy as np, hashlib, math, os, json
from scipy.signal import resample_poly
from scipy.fft import rfft, irfft, next_fast_len

SR = 44100
# 13.12: dawn 0.15->0.21, night 0.13->0.18 after the frozen-gate check (tests/GATE_PREREG.md): on dev hours 13.12
# 07/21 11 notes went missed->found, 0 found->missed, false finds unchanged. Fresh holdout: 15.12.
MOTIF_GAIN = {"deep-night": 0.12, "before-dawn": 0.13, "dawn": 0.21, "morning": 0.22, "noon": 0.24,
              "afternoon": 0.2, "dusk": 0.14, "night": 0.18}
VOICE_GAIN = 1.0      # global trim on top of VOICE_DP
# per programme: the bed is ~8 dB louder by day, so the voice gets more gain to sit ~6-8 dB under it
VOICE_DP = {"deep-night": 0.4, "before-dawn": 0.4, "dawn": 0.8, "morning": 0.7, "noon": 1.2,
            "afternoon": 1.0, "dusk": 0.5, "night": 0.25}
NAMES = ["Low Tide", "Glass Orchard", "Night Ferry", "Salt Lamp", "Slow Comet", "Paper Lantern",
         "Quiet Harbour", "Moss Clock", "Far Signal", "Snow Relay", "Amber Drift", "Hollow Bell",
         "Cloud Archive", "Tin Moon", "Soft Static", "Deep Field", "Pale Engine", "Rain Ledger",
         "Silver Dust", "Long Corridor", "Warm Vacuum", "Lighthouse", "Still Water", "Errata Dawn"]
SCALES = {"dorian": [0, 2, 3, 5, 7, 9, 10], "lydian": [0, 2, 4, 6, 7, 9, 11], "aeolian": [0, 2, 3, 5, 7, 8, 10],
          "mixolydian": [0, 2, 4, 5, 7, 9, 10], "ionian": [0, 2, 4, 5, 7, 9, 11], "phrygian": [0, 1, 3, 5, 7, 8, 10]}
# Eight dayparts (UTC hour // 3), each a different "programme": which layers play and how.
# sub = sub-bass drone (binaural beat Hz between ears, 0 = none), shimmer = high partials,
# pluck = plucked arpeggio (notes per beat), pulse = soft heartbeat kick, birds, rain, wind.
DAYPARTS = [
    dict(id="deep-night", title="Deep Night", bpm=48, slot=1.35, bright=0.15, sub=0.16, beat=4.0, shimmer=0.0,
         pluck=0.0, pulse=0.0, birds=0.0, rain=0.0, wind=0.05, bells=0.06, rev=(5.5, 8.0), oct=-12),
    dict(id="before-dawn", title="Before Dawn", bpm=54, slot=1.2, bright=0.3, sub=0.12, beat=6.0, shimmer=0.02,
         pluck=0.12, pulse=0.0, birds=0.0, rain=0.0, wind=0.035, bells=0.12, rev=(4.5, 7.0), oct=0),
    dict(id="dawn", title="Dawn", bpm=64, slot=1.0, bright=0.55, sub=0.07, beat=0.0, shimmer=0.035,
         pluck=0.3, pulse=0.0, birds=0.5, rain=0.0, wind=0.02, bells=0.2, rev=(3.5, 5.5), oct=0),
    dict(id="morning", title="Morning", bpm=76, slot=0.85, bright=0.8, sub=0.05, beat=0.0, shimmer=0.03,
         pluck=0.6, pulse=0.0, birds=0.25, rain=0.0, wind=0.0, bells=0.28, rev=(2.5, 4.0), oct=12),
    dict(id="noon", title="Noon", bpm=84, slot=0.8, bright=0.95, sub=0.06, beat=0.0, shimmer=0.025,
         pluck=0.75, pulse=0.55, birds=0.0, rain=0.0, wind=0.0, bells=0.22, rev=(2.5, 3.5), oct=12),
    dict(id="afternoon", title="Afternoon", bpm=72, slot=0.9, bright=0.7, sub=0.07, beat=0.0, shimmer=0.02,
         pluck=0.45, pulse=0.35, birds=0.0, rain=0.0, wind=0.015, bells=0.18, rev=(3.0, 4.5), oct=0),
    dict(id="dusk", title="Dusk", bpm=60, slot=1.1, bright=0.45, sub=0.1, beat=0.0, shimmer=0.045,
         pluck=0.2, pulse=0.0, birds=0.0, rain=0.0, wind=0.03, bells=0.35, rev=(4.0, 6.5), oct=0),
    dict(id="night", title="Night Rain", bpm=52, slot=1.25, bright=0.25, sub=0.12, beat=3.0, shimmer=0.015,
         pluck=0.1, pulse=0.0, birds=0.0, rain=0.05, wind=0.01, bells=0.1, rev=(5.0, 7.5), oct=0),
]
DP_SCALES = {"deep-night": ["aeolian", "phrygian", "dorian"], "before-dawn": ["dorian", "aeolian"],
             "dawn": ["lydian", "ionian", "mixolydian"], "morning": ["ionian", "lydian", "mixolydian"],
             "noon": ["ionian", "mixolydian", "lydian"], "afternoon": ["mixolydian", "dorian", "ionian"],
             "dusk": ["dorian", "aeolian", "mixolydian"], "night": ["aeolian", "dorian", "phrygian"]}
# Loudness trim per programme (dB, applied before the soft saturator), measured by tests/calib.py
# toward a contour: night quieter on purpose (-20/-19 LUFS), day around -16 LUFS.
TRIM_DB = {"deep-night": -0.7, "before-dawn": -2.6, "dawn": -4.4, "morning": -5.3, "noon": -4.4,
           "afternoon": -5.3, "dusk": -2.8, "night": -2.5}


def trim_gain(t):
    """Linear gain per sample; a programme's trim fades in over the first 60 s after it starts."""
    t = np.asarray(t, dtype=float)
    hod = (t // 3600) % 24
    dp = (hod // 3).astype(int)
    cur = np.array([TRIM_DB.get(d["id"], 0.0) for d in DAYPARTS])[dp]
    prev = np.array([TRIM_DB.get(d["id"], 0.0) for d in DAYPARTS])[(dp - 1) % 8]
    since = t - (t // 10800) * 10800
    w = np.clip(since / 60.0, 0, 1)
    return 10 ** ((prev + (cur - prev) * w) / 20)


# Follow 30 seconds of K-weighted energy. Leave headroom for the final
# saturator's gain loss and interpolate corrections over each two-second block.
FOLLOW_S, FOLLOW_WIN, FOLLOW_CLAMP = 0.9, 15, 6.0
FOLLOW_TARGET_DB = {dp["id"]: -17.45 for dp in DAYPARTS}


def _kfilter_ba(sr):
    """BS.1770 K-weighting (shelf + high-pass) as two biquads (pyloudnorm's formulas)."""
    G, Q, fc = 3.999843853973347, 0.7071752369554196, 1681.974450955533
    K = math.tan(math.pi * fc / sr); Vh = 10 ** (G / 20); Vb = Vh ** 0.4996667741545416
    a0 = 1 + K / Q + K * K
    b1 = [(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0]
    a1 = [1, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]
    Q2, fc2 = 0.5003270373238773, 38.13547087602444
    K = math.tan(math.pi * fc2 / sr); a0 = 1 + K / Q2 + K * K
    return (b1, a1), ([1, -2, 1], [1, 2 * (K * K - 1) / a0, (1 - K / Q2 + K * K) / a0])


def block_energy(x):
    """Mean K-weighted energy of a stereo block (summed channels), filters from zero state."""
    from scipy.signal import lfilter
    (b1, a1), (b2, a2) = _kfilter_ba(SR)
    y = lfilter(b2, a2, lfilter(b1, a1, x, axis=1), axis=1)
    return float((y ** 2).mean(axis=1).sum())


NOTE = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


def rng_for(*key):
    h = hashlib.sha256(("errata-radio|" + "|".join(map(str, key))).encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "little"))


GRID = 2.0          # blocks start on even UTC seconds: per-block noise seeds then match after a restart
SEED_DERIVATION = "v1: numpy PCG64 seeded with first 8 bytes (little-endian) of sha256('errata-radio|<key>|...')"


def grid_align(t):
    """Next block boundary at or after t; a restart there renders the same PCM once the reverb tail refills."""
    return math.ceil(t / GRID) * GRID


def manifest(hour):
    """Declared replay inputs for one movement (hour); render_revision is the sha256 of these canonical bytes.
    It proves what the inputs say, not that a renderer used them: tests/resume.py is the PCM check."""
    import json, os, scipy
    here = os.path.dirname(os.path.abspath(__file__))
    code = hashlib.sha256(open(os.path.join(here, "synth.py"), "rb").read()).hexdigest()
    vcode = hashlib.sha256(open(os.path.join(here, "voice.py"), "rb").read()).hexdigest()
    mv = movement(hour)
    m = {"scope": {"movement_hour": hour, "start_utc": hour * 3600, "end_utc": (hour + 1) * 3600},
         "seed": {"derivation": SEED_DERIVATION, "movement_seed": int.from_bytes(hashlib.sha256(
             ("errata-radio|mv|%d" % hour).encode()).digest()[:8], "little"), "block_grid_seconds": GRID},
         "params_sha256": hashlib.sha256(json.dumps(mv, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
         "renderer": {"synth_py_sha256": code, "voice_py_sha256": vcode, "numpy": np.__version__, "scipy": scipy.__version__, "sample_rate": SR}}
    b = json.dumps(m, sort_keys=True, separators=(",", ":")).encode()
    return m, hashlib.sha256(b).hexdigest()


def movement(hour):
    """hour = integer UTC hours since epoch. The daypart sets the programme, the hour's seed varies it."""
    r = rng_for("mv", hour)
    hod = hour % 24
    dp = DAYPARTS[hod // 3]
    scale = str(r.choice(DP_SCALES[dp["id"]]))
    root = int(r.integers(0, 12))
    j = lambda: float(r.uniform(0.8, 1.2))          # per-hour jitter
    return {"hour": hour, "name": NAMES[(hour * 7) % len(NAMES)], "scale": scale, "root": root,
            "key": f"{NOTE[root]} {scale}", "daypart": dp["id"], "daypart_title": dp["title"],
            "slot": float(r.uniform(14, 26) * dp["slot"]), "bpm": float(dp["bpm"] * r.uniform(0.92, 1.08)),
            "bright": float(min(1.0, dp["bright"] * j())), "bell_rate": float(dp["bells"] * j()),
            "detune": float(r.uniform(0.002, 0.008)), "rev": float(r.uniform(*dp["rev"])),
            "noise": float(dp["wind"] * j()), "wave": float(r.uniform(0, 1) * (0.4 + 0.6 * dp["bright"])),
            "sub": float(dp["sub"] * j()), "beat": float(dp["beat"] * j()), "shimmer": float(dp["shimmer"] * j()),
            "pluck": float(min(1.0, dp["pluck"] * j())), "pulse": float(dp["pulse"] * j()),
            "birds": float(dp["birds"] * j()), "rain": float(dp["rain"] * j()), "oct": dp["oct"],
            "pluck_tone": float(r.uniform(0.6, 1.4))}


def midi_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def env(n, a, rel, rate=SR):
    e = np.ones(n)
    na, nr = int(a * rate), int(rel * rate)
    na, nr = min(na, n // 2), min(nr, n // 2)
    e[:na] = np.sin(np.linspace(0, np.pi / 2, na)) ** 2
    e[n - nr:] = np.cos(np.linspace(0, np.pi / 2, nr)) ** 2
    return e


def lp1(x, a):
    """one-pole low-pass, vectorised via cumulative form is unstable; use scipy lfilter."""
    from scipy.signal import lfilter
    return lfilter([1 - a], [1, -a], x, axis=-1)


BED_SR = SR // 4


def pad_voice(hz, t, mv, r, arc):
    """Slowly open the upper partials independently for each string."""
    out = np.zeros((2, len(t)))
    swell = np.sin(2 * np.pi * r.uniform(0.025, 0.065) * t + r.uniform(0, 6))
    colour = (0.18 + mv["wave"]) * (0.45 + 0.65 * arc + 0.25 * swell)
    for k, d in enumerate((-mv["detune"] * .65, 0, mv["detune"] * .65)):
        phase = 2 * np.pi * hz * (1 + d) * t + r.uniform(0, 2 * np.pi)
        tone = np.sin(phase)
        tone += colour * (0.32 * np.sin(2 * phase) + 0.13 * np.sin(3 * phase))
        pan = (k - 1) * 0.6
        out[0] += tone * (1 - pan) / 2
        out[1] += tone * (1 + pan) / 2
    return out * (1 + 0.1 * swell)


def bell(hz, n, r):
    t = np.arange(n) / SR
    ratio = r.choice([2.0, 2.01, 3.0, 2.76])
    idx = 0.8 * np.exp(-t * 4)
    s = np.sin(2 * np.pi * hz * t + idx * np.sin(2 * np.pi * hz * ratio * t)) * np.exp(-t * r.uniform(0.8, 1.8))
    s *= env(n, 0.018, 0.45)
    pan = r.uniform(-0.7, 0.7)
    return np.stack([s * (1 - pan) / 2, s * (1 + pan) / 2])


def pluck(hz, n, r, tone=1.0):
    """additive plucked string: exact pitch, upper harmonics die faster."""
    t = np.arange(n, dtype=np.float32) / SR
    s = np.zeros(n)
    base = r.uniform(1.15, 1.85)
    for k in range(1, 9):
        if hz * k > 9000:
            break
        s += (1 / k ** (1.1 + 0.5 / tone)) * np.sin(2 * np.pi * hz * k * t + r.uniform(0, 6)) * np.exp(-t * base * (1 + 0.65 * (k - 1) / tone))
    s *= env(n, 0.006, 0.32)
    pan = r.uniform(-0.5, 0.5)
    return np.stack([s * (1 - pan) / 2, s * (1 + pan) / 2])


def kick(n, r):
    """soft muffled heartbeat: sine with a falling pitch."""
    t = np.arange(n) / SR
    f = 48 + 60 * np.exp(-t * 28)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)
    s[: int(0.002 * SR)] *= np.linspace(0, 1, int(0.002 * SR))
    return np.stack([s, s])


def bird(r):
    """a short phrase of 2-5 chirps: fast sine sweeps in the 2-6 kHz band."""
    out = []
    f0 = r.uniform(2200, 4200)
    for _ in range(int(r.integers(2, 6))):
        d = r.uniform(0.05, 0.14)
        n = int(d * SR)
        t = np.arange(n) / SR
        f = f0 * (1 + r.uniform(-0.35, 0.45) * t / d)
        s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / d) ** 2
        out += [s, np.zeros(int(r.uniform(0.03, 0.12) * SR))]
    s = np.concatenate(out)
    pan = r.uniform(-0.9, 0.9)
    return np.stack([s * (1 - pan) / 2, s * (1 + pan) / 2])


def lead_phase(hz, n, ph0=0.0, t0=0.0):
    """running phase of the motif voice. t0 = the vibrato clock at sample 0, ph0 = the phase one sample before it.
    Defaults give the original note. A same-pitch repeat continues the ringing note: ph0 = old[n0 - 1] and
    t0 = old t0 + n0 / SR, so new[j] == old[n0 + j] (carrier and vibrato clock; repeat_control.py, #1091)."""
    t = t0 + np.arange(n) / SR
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5.2 * t) * np.clip((t - 0.25) * 3, 0, 1)
    return ph0 + 2 * np.pi * np.cumsum(hz * vib) / SR


def lead_continue(hz, n0, ph0, t0):
    """(ph0, t0) for a same-pitch note struck n0 samples after a ringing note that started with (ph0, t0)."""
    return float(lead_phase(hz, n0, ph0, t0)[-1]), t0 + n0 / SR


def lead(hz, n, r, ph0=0.0, t0=0.0):
    """motif voice: a soft, centred sine with two harmonics and a late gentle vibrato, so the hour's tune
    stands out from the plucks and bells around it."""
    ph = lead_phase(hz, n, ph0, t0)
    s = np.sin(ph) + 0.28 * np.sin(2 * ph) + 0.08 * np.sin(3 * ph)
    s *= env(n, 0.035, min(0.5, n / SR * 0.5))
    return np.stack([s, s]) * 0.5


MOTIF_EVERY = 150.0   # seconds between motif appearances (rounded to whole slots)
MOTIF_FLOOR = 60     # MIDI C4: no motif appearance starts below it (masking check 13.12)
MOTIF_ECHO = 40.0     # the second, unchanged statement follows the first this soon, so the ear gets one easy match
# contour-keeping variations first, contour-changing ones (inversion, retrograde) last: a listener who loses the
# tune then tells us which transform lost them (markedet, board 13.12)
VARIATIONS = ["statement", "statement", "sequence", "augmented", "fragment", "inversion", "retrograde", "sequence", "statement"]


def motif(mv):
    """The hour's tune: 4-7 notes as scale degrees (0 = the hour's root) and lengths in eighth notes.
    Mostly steps, one leap at most, ends on a chord tone of the tonic with a long note."""
    r = rng_for("motif", mv["hour"])
    n = int(r.integers(4, 8))
    degs, leaped = [int(r.choice([0, 2, 4]))], False
    for _ in range(n - 2):
        step = int(r.choice([-1, 1, 1, -2, 2, 3, -3, 4] if not leaped else [-1, 1, 1, -2, 2]))
        leaped = leaped or abs(step) >= 3
        degs.append(max(-3, min(9, degs[-1] + step)))
    degs.append(min((0, 2, 4, 7), key=lambda d: abs(d - degs[-1])))
    durs = [int(r.choice([1, 1, 2, 2, 2, 3])) for _ in range(n - 1)] + [4]
    return {"degrees": degs, "durs": durs}


def motif_slots(mv, avoid=()):
    """Slots of this hour that carry the motif: the first in the second slot, the unchanged repeat ~MOTIF_ECHO s
    later, then one every ~MOTIF_EVERY s; each moved later past a sung phrase (never in the last slot)."""
    nslots = int(math.ceil(3600 / mv["slot"]))
    k = max(2, int(round(MOTIF_EVERY / mv["slot"])))
    e = max(1, int(round(MOTIF_ECHO / mv["slot"])))
    out, want = [], 1
    while want < nslots - 1:
        i = max(want, out[-1] + 1 if out else 0)
        while i in avoid or i - 1 in avoid:
            i += 1
        if i >= nslots - 1:
            break
        out.append(i)
        want = i + (e if len(out) == 1 else k)
    return out


def motif_notes(mv, deg, n_th):
    """The n-th appearance in the hour, varied: (variation name, [(midi, start_eighths, len_eighths)])."""
    m = motif(mv)
    var = VARIATIONS[n_th % len(VARIATIONS)]
    d, ln = list(m["degrees"]), list(m["durs"])
    shift = 0
    if var == "sequence":
        shift = deg if deg <= 3 else deg - 7          # same shape, moved to the current chord's root
    elif var == "inversion":
        d = [2 * d[0] - x for x in d]
        shift = deg if deg <= 3 else deg - 7
    elif var == "retrograde":
        d, ln = d[::-1], ln[::-1][1:] + [4]
    elif var == "augmented":
        ln = [x * 2 for x in ln]
    elif var == "fragment":
        h = max(2, len(d) // 2)
        d, ln = d[:h] * 2, (ln[:h - 1] + [2]) * 2
    sc = SCALES[mv["scale"]]
    base = 60 + mv["root"]
    notes, at = [], 0
    for x, l in zip(d, ln):
        x += shift
        notes.append((base + sc[x % 7] + 12 * (x // 7), at, l))
        at += l
    # register floor: below C4 the tune sits on the pad and bass and is masked (tests/masking.py, 13.12: dawn notes
    # at 220-370 Hz were 0-3 dB over the bed in their own bands and 18 of 54 were recovered), so lift it an octave
    if min(m for m, _, _ in notes) < MOTIF_FLOOR:
        notes = [(m + 12, a, l) for m, a, l in notes]
    return var, notes


# Each phrase returns by a different route. Degrees are zero based.
PATHS = ((0, 5, 3, 1, 4, 2, 3, 4),
         (0, 2, 5, 3, 0, 1, 5, 4),
         (0, 3, 2, 5, 1, 3, 6, 4),
         (0, 4, 5, 2, 3, 1, 4, 3))


def chord_for(mv, slot_idx):
    """Reconstruct just this phrase, so seeking never needs a prior voicing."""
    sc = SCALES[mv["scale"]]
    phrase, pos = divmod(slot_idx, 8)
    r = rng_for("phrase", mv["hour"], phrase)
    path = PATHS[int(r.integers(len(PATHS)))]
    # In the last slot, favour notes shared with the next tonic seventh.
    # Its pitch classes are fixed even though its inversion varies.
    pivot = set()
    if (slot_idx + 1) * mv["slot"] >= 3600:
        nxt = movement(mv["hour"] + 1)
        pivot = {(nxt["root"] + SCALES[nxt["scale"]][d]) % 12 for d in (0, 2, 4, 6)}

    def pitch(d):
        return mv["root"] + sc[d % 7] + 12 * (d // 7)

    notes = [50, 55, 60, 65]
    for j, deg in enumerate(path[:pos + 1]):
        if pivot and j == pos:
            deg = max((d for d in range(7) if pitch(d + 4) - pitch(d) == 7),
                      key=lambda d: sum(pitch(d + k) % 12 in pivot for k in (0, 2, 4, 6)))
        # Substitute a consonant triad for the mode's diminished chord.
        if pitch(deg + 4) - pitch(deg) == 6:
            deg = (deg + 2) % 7
        colour = 6 if j == 0 or (pivot and j == pos) or r.random() < 0.65 else 8
        pcs = {pitch(deg + k) % 12 for k in (0, 2, 4, colour)}
        pool = [m for m in range(45, 73) if m % 12 in pcs]
        # Prefer small steps and stationary common tones, with a gentle register bias.
        def cost(v):
            return sum((a - b) ** 2 for a, b in zip(v, notes)) + 10 * len(set(notes) - set(v)) + (sum(v) / 4 - 58) ** 2

        notes = min((pool[k:k + 4] for k in range(len(pool) - 3)), key=cost)
    return deg, notes


def bloom(mv, i):
    """Two overlapping swells, sampled once per overlapping pad."""
    t = i * mv["slot"]
    phase = rng_for("arc", mv["hour"]).uniform(0, 2 * math.pi)
    return 0.5 + 0.32 * math.sin(phase + math.tau * t / 241) + 0.18 * math.sin(math.tau * t / 137 + 2 * phase)


class Radio:
    """Renders audio in blocks. Events are scheduled by absolute UTC time and written whole into
    a future buffer, so long tails overlap naturally."""

    def __init__(self, t0, skip_voice=()):
        self.skip_voice = set(map(tuple, skip_voice))   # (hour, slot) phrases the live station did not have ready
        self.t = float(t0)              # absolute time of the next sample to emit
        self.buf = np.zeros((2, SR * 90))
        self.used = 0
        self.done_slots = set()
        self.done_bells = set()
        self.rev_tail = np.zeros((2, 0))
        self.ir_key = None
        self.now = {}
        self.wind_state = np.zeros(2)
        self.dc_state = np.zeros((2, 1))
        self.fol_e, self.fol_g = [], None      # follower: last block energies, previous block gain (dB)
        self.vslots, self.voice_events, self.voice_missed = {}, [], []
        self.mslots, self.motif_events = {}, []

    def _ir(self, secs):
        key = secs
        if self.ir_key != key:
            r = rng_for("ir", key)
            n = int(secs * SR)
            tt = np.arange(n) / SR
            dec = np.exp(-tt * 6.9 / secs)
            ir = r.standard_normal((2, n)) * dec
            ir = lp1(ir, 0.6)
            ir /= np.sqrt((ir ** 2).sum(axis=1, keepdims=True))
            self.ir, self.ir_key = ir * 0.9, key
            self.fft_size = None
        return self.ir

    def _add(self, at, sig):
        off = int(round((at - self.t) * SR))
        if off < 0:
            sig = sig[:, -off:]
            off = 0
        end = min(off + sig.shape[1], self.buf.shape[1])
        if end > off:
            self.used = max(self.used, end)
            self.buf[:, off:end] += sig[:, : end - off]

    def _schedule(self, until):
        # chord slots within each hour
        h0 = int(self.t // 3600) - 1
        for hour in range(h0, int(until // 3600) + 1):
            mv = movement(hour)
            L = mv["slot"]
            nslots = int(math.ceil(3600 / L))
            first = max(0, int((self.t - 60 - hour * 3600) // L))
            for i in range(first, nslots):
                st = hour * 3600 + i * L
                if st > until:
                    break
                if (hour, i) in self.done_slots or st + max(1.7 * L, 40) < self.t:
                    continue
                self.done_slots.add((hour, i))
                r = rng_for("pad", hour, i)
                deg, notes = chord_for(mv, i)
                arc = bloom(mv, i)
                n = int(L * 1.7 * BED_SR)
                tt = np.arange(n) / BED_SR
                e = env(n, L * 0.6, L * 0.7, BED_SR)
                sig = np.zeros((2, n))
                for m in notes:
                    sig += pad_voice(midi_hz(m), tt, mv, r, arc) * 0.055
                bass = 36 + (mv["root"] + SCALES[mv["scale"]][deg]) % 12
                b = np.sin(2 * np.pi * midi_hz(bass) * tt) * 0.065
                sig += np.stack([b, b])
                cut = math.exp(-math.tau * (175 + 490 * mv["bright"] + 140 * arc) / BED_SR)
                sig = lp1(sig, cut) * (1.35 + 1.25 * mv["bright"])
                # Sparse bells one or two octaves above the pad.
                nb = r.poisson(mv["bell_rate"] * L * (0.28 + arc))
                for j in range(nb):
                    bt = st + r.uniform(0, L)
                    d = int(r.integers(0, 10))
                    m = notes[d % 4] + (24 if d >= 8 else 12)
                    self._add(bt, bell(midi_hz(m), int(4 * SR), r) * r.uniform(0.04, 0.09))
                # sub-bass drone on the root; at night the ears get slightly different
                # frequencies (a binaural beat of mv["beat"] Hz, felt on headphones)
                if mv["sub"] > 0:
                    f = midi_hz(bass - 12)
                    f = f * 2 if f < 30 else f
                    am = 0.75 + 0.25 * np.sin(2 * np.pi * r.uniform(0.04, 0.1) * tt)
                    sl = np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * f * 1.5 * tt)
                    sr_ = np.sin(2 * np.pi * (f + mv["beat"]) * tt) + 0.3 * np.sin(2 * np.pi * f * 1.5 * tt)
                    sig += np.stack([sl, sr_]) * am * mv["sub"] * 0.75
                # shimmer: chord tones two and three octaves up, each with its own slow tremolo
                if mv["shimmer"] > 0:
                    sh = np.zeros((2, n))
                    for m in notes:
                        for up in (24, 31, 36):
                            f = midi_hz(m + up)
                            if f > 4400:
                                continue
                            trem = 0.5 + 0.5 * np.sin(2 * np.pi * r.uniform(0.05, 0.3) * tt + r.uniform(0, 6))
                            p = r.uniform(-0.8, 0.8)
                            w = np.sin(2 * np.pi * f * tt + r.uniform(0, 6)) * trem
                            sh += np.stack([w * (1 - p) / 2, w * (1 + p) / 2])
                    sig += sh * mv["shimmer"] * (0.2 + arc) / len(notes)
                self._add(st, resample_poly(sig * e, 4, 1, axis=1))
                beat = 60.0 / mv["bpm"]
                # plucked arpeggio on an eighth-note grid; a phrase rests now and then
                if mv["pluck"] > 0:
                    pool = sorted(set(notes + [notes[0] + 12, notes[1] + 12]))
                    steps = int(L / (beat / 2))
                    idx = int(r.integers(0, len(pool)))
                    for k in range(steps):
                        if (k // 16) % 3 == 2 and r.random() < 0.7:
                            continue
                        accent = 1.0 if k % 4 == 0 else 0.6
                        if r.random() > mv["pluck"] * (0.35 + arc) * (1.3 if k % 2 == 0 else 0.6):
                            continue
                        idx = (idx + int(r.choice([-1, 1, 1, 2, -2]))) % len(pool)
                        m = pool[idx] + 12 + min(0, mv["oct"])
                        swing = (beat / 2) * (0.08 if k % 2 else 0.0)
                        self._add(st + k * beat / 2 + swing, pluck(midi_hz(m), int(2.2 * SR), r, mv["pluck_tone"]) * 0.05 * accent)
                # soft pulse: a muffled kick on every beat, quieter off the one
                if mv["pulse"] > 0:
                    kk = kick(int(0.6 * SR), r)
                    for k in range(int(L / beat)):
                        if arc < 0.2 or (k // 8) % 4 == 3:
                            continue
                        self._add(st + k * beat, kk * mv["pulse"] * (0.11 if k % 4 == 0 else 0.07))
                # a sung phrase (CHIMERA voice, rendered ahead by voice_worker.py); skipped if not ready
                self._voice(hour, i, st, L)
                # the hour's motif, a few times an hour, varied each time (after _voice: it knows the sung slots)
                self._motif(hour, mv, i, st, deg, beat)
                # birds at dawn
                if mv["birds"] > 0:
                    for _ in range(r.poisson(mv["birds"] * L / 8)):
                        self._add(st + r.uniform(0, L), bird(r) * r.uniform(0.008, 0.02))
                self.done_slots = {k for k in self.done_slots if k[0] >= hour - 1}

    def _motif(self, hour, mv, slot, st, deg, beat):
        if self.mslots.get(hour) is None:
            self.mslots = {k: v for k, v in self.mslots.items() if k >= hour - 1}
            self.mslots[hour] = motif_slots(mv, self.vslots.get(hour, set()))
        ms = self.mslots[hour]
        if slot not in ms:
            return
        r = rng_for("motif-play", hour, slot)
        var, notes = motif_notes(mv, deg, ms.index(slot))
        e8 = beat / 2
        at0 = st + e8 * 2
        gain = MOTIF_GAIN.get(mv["daypart"], 0.05)
        prev = None   # (midi, start offset in samples, length, ph0, t0) of the last lead note
        for m, a, l in notes:
            at, n = at0 + a * e8, int((l * e8 + 0.6) * SR)
            off = int(round((at - self.t) * SR))      # the sample _add will place it at
            ph0 = t0 = 0.0
            if prev and prev[0] == m and 0 < off - prev[1] < prev[2]:
                # a re-struck pitch while the last note still rings: continue its carrier and vibrato clock,
                # so the two add in phase instead of cancelling (8 of 25 pitches dipped with a phase reset)
                ph0, t0 = lead_continue(midi_hz(m), off - prev[1], prev[3], prev[4])
            self._add(at, lead(midi_hz(m), n, r, ph0, t0) * gain)
            prev = (m, off, n, ph0, t0)
        end = at0 + sum(l for _, _, l in notes) * e8
        self.motif_events = [e for e in self.motif_events if e[1] > self.t - 5] + [
            (at0, end, {"variation": var, "notes": [NOTE[m % 12] + str(m // 12 - 1) for m, _, _ in notes],
                        "appearance": ms.index(slot) + 1, "of": len(ms)})]

    def _voice(self, hour, slot, st, L):
        if hour not in self.vslots:
            self.vslots = {k: v for k, v in self.vslots.items() if k >= hour - 1}
            self.vslots[hour] = set(voice.phrase_slots(hour))
        if slot not in self.vslots[hour]:
            return
        if (hour, slot) in self.skip_voice:
            return
        f = voice.cache_path(hour, slot)
        if not os.path.exists(f):
            self.voice_missed.append((hour, slot))
            return
        try:
            x = np.load(f).astype(np.float64)
            meta = json.load(open(voice.meta_path(hour, slot)))
        except Exception:
            return
        at = st + L * 0.12
        self._add(at, x * VOICE_GAIN * VOICE_DP.get(meta["daypart"], 0.4) * meta.get("gain", 1.0))
        self.voice_events = [e for e in self.voice_events if e[1] > self.t - 5] + [
            (at, at + x.shape[1] / SR, {"lyrics": meta["lyrics"], "body": meta["body"],
                                       "harmony": bool(meta.get("harmony")), "words": meta["words"]})]

    def render(self, secs=2.0):
        n = int(secs * SR)
        self._schedule(self.t + secs + 2)
        out = self.buf[:, :n].copy()
        # Shift only the scheduled audio, leaving the unused buffer untouched.
        remaining = max(0, self.used - n)
        self.buf[:, :remaining] = self.buf[:, n:self.used]
        self.buf[:, remaining:self.used] = 0
        self.used = remaining
        mv = movement(int(self.t // 3600))
        # wind / tape-hiss texture
        r = rng_for("noise", int(self.t))
        nz = r.standard_normal((2, n)) * mv["noise"]
        from scipy.signal import lfilter
        nz, state = lfilter([0.02], [1, -0.98], nz, axis=1, zi=self.wind_state[:, None])
        self.wind_state = state[:, 0]
        out += nz
        if mv["rain"] > 0:
            # rain: high-passed hiss with a slow swell plus sparse droplets
            rr = rng_for("rain", int(self.t))
            hiss = rr.standard_normal((2, n))
            hiss = hiss - lp1(hiss, 0.7)
            sw = 0.7 + 0.3 * np.sin(2 * np.pi * (self.t + np.arange(n) / SR) / 23.0)
            drops = (rr.random((2, n)) < 40 / SR) * rr.uniform(0.3, 1.0, (2, n))
            drops = lp1(drops, 0.85) * 3
            night_time = self.t % 10800 + np.arange(n) / SR
            fade = np.minimum(1, np.minimum(night_time, 10800 - night_time) / 12)
            out += (hiss * 0.18 * sw + drops) * mv["rain"] * fade
        # reverb (overlap-add with carried tail)
        ir = self._ir(mv["rev"])
        length = n + ir.shape[1] - 1
        size = next_fast_len(length, real=True)
        if self.fft_size != size:
            self.ir_fft = rfft(ir, size)
            self.fft_size = size
        wet = irfft(rfft(out, size) * self.ir_fft, size)[:, :length]
        if self.rev_tail.shape[1]:
            k = min(self.rev_tail.shape[1], wet.shape[1])
            wet[:, :k] += self.rev_tail[:, :k]
            if self.rev_tail.shape[1] > k:
                wet = np.concatenate([wet, self.rev_tail[:, k:]], axis=1)
        self.rev_tail = wet[:, n:]
        mix = 0.55 * out + 0.45 * wet[:, :n]
        # Reject wind and droplet DC while retaining the lowest drone.
        pole = math.exp(-math.tau * 14 / SR)
        mix, self.dc_state = lfilter([1, -1], [1, -pole], mix, axis=1, zi=self.dc_state)
        mix = mix * trim_gain(self.t + np.arange(n) / SR)
        self.fol_e = (self.fol_e + [block_energy(mix)])[-FOLLOW_WIN:]
        lvl = -0.691 + 10 * math.log10(sum(self.fol_e) / len(self.fol_e) + 1e-12)
        g = float(np.clip(FOLLOW_S * (FOLLOW_TARGET_DB[mv["daypart"]] - lvl), -FOLLOW_CLAMP, FOLLOW_CLAMP))
        g0 = g if self.fol_g is None else self.fol_g
        self.fol_g = g
        env = 10 ** (np.linspace(g0, g, n, endpoint=False) / 20)
        mix = np.tanh(mix * 1.2 * env) * 0.8
        si = int((self.t - mv["hour"] * 3600) // mv["slot"])
        ch = chord_for(mv, si)[1]
        if getattr(self, "_rev_hour", None) != mv["hour"]:
            self._rev_hour, self._rev = mv["hour"], manifest(mv["hour"])[1]
        h0 = mv["hour"] * 3600
        self.now = {"t": self.t, "movement": mv["name"], "key": mv["key"], "chord": [NOTE[m % 12] for m in ch],
                    "slot_seconds": round(mv["slot"], 4), "reverb_seconds": round(mv["rev"], 1),
                    "brightness": round(mv["bright"], 2), "daypart": mv["daypart"], "daypart_title": mv["daypart_title"],
                    "bpm": round(mv["bpm"]), "binaural_beat_hz": round(mv["beat"], 1) if mv["sub"] > 0 else 0,
                    "layers": [k for k in ("sub", "shimmer", "pluck", "pulse", "birds", "rain") if mv[k] > 0] + ["pad", "bells"] + (["wind"] if mv["noise"] > 0 else []),
                    "cover": "/covers/" + mv["daypart"] + ".jpg", "next_movement_utc": (mv["hour"] + 1) * 3600,
                    "movement_started_utc": h0, "elapsed_in_movement": round(self.t - h0, 1),
                    "slot_index": si, "slot_started_utc": round(h0 + si * mv["slot"], 3),
                    "next_slot_utc": round(min(h0 + (si + 1) * mv["slot"], h0 + 3600), 3),
                    "loudness_follower_db": round(self.fol_g, 2), "render_revision": self._rev, "manifest": "/manifest/%d.json" % mv["hour"],
                    "voice": next(({**e[2], "started_utc": round(e[0], 1), "ends_utc": round(e[1], 1)}
                                   for e in self.voice_events if e[0] <= self.t < e[1]), None),
                    "motif": next(({**e[2], "started_utc": round(e[0], 1), "ends_utc": round(e[1], 1)}
                                   for e in self.motif_events if e[0] <= self.t < e[1]), None),
                    "voice_engine": "CHIMERA physical-model voice (MIT)"}
        self.t += secs
        return mix


import voice  # noqa: E402  (voice imports synth's helpers)
