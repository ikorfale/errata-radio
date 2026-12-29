"""errata radio: procedural ambient synth. Deterministic in UTC time: the music at second t
depends only on t (seeded per chord slot), so a restart resumes the same piece.
Each UTC hour is a 'movement' with its own scale, root, tempo of change, timbre and reverb."""
import numpy as np, hashlib, math, os, json
from functools import lru_cache
from itertools import product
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
DAYLIGHT = {"dawn": 0.62, "morning": 1.0, "noon": 0.88, "afternoon": 0.55}
# Static input trims keep the 30-second loudness follower near the centre of its range.
TRIM_DB = {"deep-night": -0.7, "before-dawn": -2.6, "dawn": -4.4, "morning": -5.3, "noon": -4.4,
           "afternoon": -5.3, "dusk": -2.8, "night": -2.5}


# Stations (19.12, #1025). "" = Longwave, the main station: every code path below is unchanged for it.
# Another station is a separate radio.py process (RADIO_STATION=<id>, own port and manifest dir) that plays only
# its own programmes, one per 3-hour block in rotation, with its own seeds, so it never repeats Longwave's hour.
STATIONS = {"sleep": dict(title="Longwave Sleep", dayparts=["deep-night", "night", "deep-night", "before-dawn"],
                          voice=False, about="night programmes only, no voices, no pulse")}
STATION = os.environ.get("RADIO_STATION", "")
if STATION and STATION not in STATIONS:
    raise SystemExit("unknown RADIO_STATION %r" % STATION)
DP_INDEX = {d["id"]: i for i, d in enumerate(DAYPARTS)}


def station_dp(hour):
    """Index into DAYPARTS of the programme playing in this UTC hour (int or int array) on this station."""
    if not STATION:
        return (hour % 24) // 3
    rot = np.array([DP_INDEX[d] for d in STATIONS[STATION]["dayparts"]])
    return rot[(np.asarray(hour) // 3) % len(rot)]


def trim_gain(t):
    """Linear gain per sample; a programme's trim fades in over the first 60 s after it starts."""
    t = np.asarray(t, dtype=float)
    hod = (t // 3600) % 24
    dp = (hod // 3).astype(int)
    trims = np.array([TRIM_DB.get(d["id"], 0.0) for d in DAYPARTS])
    if STATION:
        h = (t // 3600).astype(np.int64)
        cur, prev = trims[station_dp(h)], trims[station_dp(h - 3)]
    else:
        cur = trims[dp]
        prev = trims[(dp - 1) % 8]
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
    gcode = hashlib.sha256(open(os.path.join(here, "guests.py"), "rb").read()).hexdigest()
    vcode = hashlib.sha256(open(os.path.join(here, "voice.py"), "rb").read()).hexdigest()
    mv = movement(hour)
    m = {"scope": {"movement_hour": hour, "start_utc": hour * 3600, "end_utc": (hour + 1) * 3600},
         "seed": {"derivation": SEED_DERIVATION, "movement_seed": int.from_bytes(hashlib.sha256(
             ("errata-radio|mv|%d" % hour).encode()).digest()[:8], "little"), "block_grid_seconds": GRID},
         "params_sha256": hashlib.sha256(json.dumps(mv, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
         "renderer": {"synth_py_sha256": code, "voice_py_sha256": vcode, "guests_py_sha256": gcode,
                      "numpy": np.__version__, "scipy": scipy.__version__, "sample_rate": SR}}
    if COMMS_FROM <= hour < COMMS_UNTIL and not STATION:
        m["renderer"]["comms_catalogue_sha256"] = comms_catalogue()["sha256"]
    if warm_hour(hour):
        import warm
        m["renderer"]["warm_sha256"] = warm.digest()
    import midnights
    if midnights.rings_in(hour):               # only the hours that have a New Year bell name its code
        m["renderer"]["midnights_py_sha256"] = hashlib.sha256(open(os.path.join(here, "midnights.py"), "rb").read()).hexdigest()
    b = json.dumps(m, sort_keys=True, separators=(",", ":")).encode()
    return m, hashlib.sha256(b).hexdigest()


# Key walk (19.12): until hour KEY_WALK_FROM each hour drew its root at random, so 26% of hour changes landed on
# the farthest key (2 shared notes of 7) and 42% shared 3 or fewer. From then on the hour's note collection follows a
# slow deterministic curve on the circle of fifths (slope under 1 per hour, so neighbours share 6 or 7 notes), and the
# daypart's mode picks the centre inside it: some hours modulate by a fifth, some keep the notes and move the centre.
# Hours before KEY_WALK_FROM keep their old roots, so replays of past hours are unchanged.
KEY_WALK_FROM = 499357                          # 2026-12-19 13:00 UTC
MODE_OFFSET = {"ionian": 0, "dorian": 2, "phrygian": 4, "lydian": 5, "mixolydian": 7, "aeolian": 9}


def fifths_pos(hour):
    """position of the hour's diatonic collection on the circle of fifths (0 = C ionian set), a pure function of hour."""
    x = 0.15 * hour + 2.5 * math.sin(2 * math.pi * hour / 53 + 1.3) + 1.5 * math.sin(2 * math.pi * hour / 19 + 0.4)
    return int(math.floor(x + 0.5)) % 12


def walk_root(hour, scale):
    return (7 * fifths_pos(hour) + MODE_OFFSET[scale]) % 12


# Moonlight (19.12, #1046): from hour SKY_FROM the moon's illumination at mid-hour (sky.py, pure, so replay needs
# no recording) colours the night programmes: more shimmer and more bells under a bright moon, a faint shimmer even
# in Deep Night at full moon, less of both near new moon. Day programmes are untouched. No random draws are added,
# so every other parameter of the hour stays as it was. Hours before SKY_FROM are unchanged.
SKY_FROM = 499359                               # 2026-12-19 15:00 UTC
# Warm sound (29.12): from hour WARM_FROM (29 December 2026, 09:00 UTC) Longwave plays the same score on modelled analogue voices and recorded
# instruments (warm.py). Earlier hours, and the Sleep station, keep the sine partials, so their replays hold.
WARM_FROM = int(os.environ.get("RADIO_WARM_FROM", 499593))
# level of each programme before the follower, matched to the old sound's (tests/warm_levels.py)
WARM_TRIM_DB = {"deep-night": -1.4, "before-dawn": 0.6, "dawn": 2.4, "morning": 5.0, "noon": 3.8, "afternoon": 0.2,
                "dusk": 1.6, "night": -1.0}


WARM_BANK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "warm", "bank.json")


def warm_hour(hour):
    return hour >= WARM_FROM and not STATION and os.path.exists(WARM_BANK)     # no recordings here: the old sound


def warm_gain(t, hour):
    """the programme's trim, reached over the first minute from the one before (0 dB for the old sound)"""
    a, b = (WARM_TRIM_DB[DAYPARTS[int(station_dp(h))]["id"]] if warm_hour(h) else 0.0 for h in (hour - 1, hour))
    return 10 ** ((a + (b - a) * np.clip((t - hour * 3600) / 60, 0, 1)) / 20)


NIGHT_DP = ("deep-night", "before-dawn", "dusk", "night")
MOON_SHIMMER = 0.03
MOON_RANK = 0.45


def movement(hour):
    """hour = integer UTC hours since epoch. The daypart sets the programme, the hour's seed varies it."""
    r = rng_for("mv", STATION, hour) if STATION else rng_for("mv", hour)
    hod = hour % 24
    dp = DAYPARTS[int(station_dp(hour))]
    scale = str(r.choice(DP_SCALES[dp["id"]]))
    root = int(r.integers(0, 12))               # drawn always, so every later draw of the hour stays the same
    if hour >= KEY_WALK_FROM:
        root = walk_root(hour, scale)
    j = lambda: float(r.uniform(0.8, 1.2))          # per-hour jitter
    mv = {"hour": hour, "name": NAMES[(hour * 7) % len(NAMES)], "scale": scale, "root": root,
            "key": f"{NOTE[root]} {scale}", "daypart": dp["id"], "daypart_title": dp["title"],
            "slot": float(r.uniform(14, 26) * dp["slot"]), "bpm": float(dp["bpm"] * r.uniform(0.92, 1.08)),
            "bright": float(min(1.0, dp["bright"] * j())), "bell_rate": float(dp["bells"] * j()),
            "detune": float(r.uniform(0.002, 0.008)), "rev": float(r.uniform(*dp["rev"])),
            "noise": float(dp["wind"] * j()), "wave": float(r.uniform(0, 1) * (0.4 + 0.6 * dp["bright"])),
            "sub": float(dp["sub"] * j()), "beat": float(dp["beat"] * j()), "shimmer": float(dp["shimmer"] * j()),
            "pluck": float(min(1.0, dp["pluck"] * j())), "pulse": float(dp["pulse"] * j()),
            "birds": float(dp["birds"] * j()), "rain": float(dp["rain"] * j()), "oct": dp["oct"],
            "pluck_tone": float(r.uniform(0.6, 1.4))}
    if hour >= SKY_FROM:
        mv = _moonlight(mv, hour)
    return mv


def _moonlight(mv, hour):
    import sky
    m = sky.moon((hour + 0.5) * 3600)
    mv["moon_illum"], mv["moon_name"] = float(m["illum"]), m["name"]
    if mv["daypart"] in NIGHT_DP:
        il = m["illum"]
        mv["moonlit"] = float(il)                   # harmonics(): a thin silver rank, like daylight's
        mv["shimmer"] = float(mv["shimmer"] * (0.4 + 1.4 * il) + MOON_SHIMMER * il)
        mv["bell_rate"] = float(mv["bell_rate"] * (0.6 + 0.8 * il))
    return mv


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


def pad_voice(hz, t, mv, r, arc, start=0.0):
    """Slowly open the upper partials independently for each string."""
    out = np.zeros((2, len(t)))
    swell = np.sin(2 * np.pi * r.uniform(0.025, 0.065) * t + r.uniform(0, 6))
    light = DAYLIGHT.get(mv["daypart"], 0.0)
    colour = (0.18 + mv["wave"] + 0.36 * light) * (0.45 + 0.65 * arc + 0.25 * swell)
    for k, d in enumerate((-mv["detune"] * .65, 0, mv["detune"] * .65)):
        # The central string keeps phase across shared pitches, even at an
        # hour boundary. The two detuned strings bow independently.
        phase0 = (start * hz) % 1 if k == 1 else r.random()
        phase = math.tau * (hz * (1 + d) * t + phase0)
        tone = np.sin(phase)
        tone += colour * (0.32 * np.sin(2 * phase) + 0.13 * np.sin(3 * phase))
        if k == 1 and light:
            tone += light * colour * (0.11 * np.sin(4 * phase) + 0.06 * np.sin(6 * phase))
        pan = (k - 1) * 0.6 + 0.14 * swell
        out[0] += tone * (1 - pan) / 2
        out[1] += tone * (1 + pan) / 2
    return out * (1 + 0.1 * swell)


def harmonics(notes, t, mv, r, arc):
    """Gently brushed upper strings. Daylight adds a higher, thinner rank,
    derived from each played pitch and moving with that string.
    """
    light = DAYLIGHT.get(mv["daypart"], 0.0)
    sh = np.zeros((2, len(t)))
    ranks = [(4, 1.0), (6, 0.82), (8, 0.66)]
    if light:
        ranks += [(12, 0.58 * light), (16, 0.35 * light)]
    moon = mv.get("moonlit", 0.0)                  # only hours from SKY_FROM carry it
    if moon:
        ranks += [(10, MOON_RANK * moon), (14, 0.6 * MOON_RANK * moon)]
    for m in notes:
        hz = midi_hz(m)
        pan = r.uniform(-0.7, 0.7)
        sway = np.sin(math.tau * r.uniform(0.016, 0.037) * t + r.uniform(0, math.tau))
        string = np.zeros(len(t))
        for partial, weight in ranks:
            f = hz * partial
            if f > 4400:
                break
            trem = 0.5 + 0.5 * np.sin(math.tau * r.uniform(0.04, 0.14) * t + r.uniform(0, math.tau))
            string += weight * np.sin(math.tau * f * t + r.uniform(0, math.tau)) * trem
        sh[0] += string * (1 - pan - 0.2 * sway)
        sh[1] += string * (1 + pan + 0.2 * sway)
    return sh * mv["shimmer"] * (1 + 2.4 * light) * (0.25 + arc) / (2 * len(notes))


def pluck_line(notes, mv, arc, activity, r):
    """A small broken chord answers the tune. Follow its direction through
    the voicing, leaving the last part of each two-bar group unplayed.
    """
    eighth = 30 / mv["bpm"]
    light = DAYLIGHT.get(mv["daypart"], 0.0)
    degrees = motif(mv)["degrees"]
    order = {d: j for j, d in enumerate(sorted(set(degrees)))}
    figure = [order[d] for d in degrees]
    pool = notes + [m + 12 for m in notes[:2]]
    # Entries lean into the offbeat, but a rest never moves the next one.
    density = mv["pluck"] * activity * (0.55 + 0.7 * arc)
    for bar in range(0, int(mv["slot"] / eighth), 16):
        if r.random() > min(1.0, 1.8 * density):
            continue
        offset = int(r.integers(len(pool) - max(figure)))
        for k, step in zip((0, 3, 4, 7, 9, 10), figure):
            at = (bar + k + (0.08 if k % 2 else 0)) * eighth
            if at >= mv["slot"] or (k and r.random() > 0.42 + 0.55 * density):
                continue
            m = pool[offset + step] + 12
            accent = 1 if k == 0 else 0.82 if k == 4 else 0.62
            tone = mv["pluck_tone"] * (1 + light * (0.45 + 0.6 * arc))
            if warm_hour(mv["hour"]):
                import warm
                yield at, warm.figure(mv["daypart"], m, r) * 0.13 * accent
                continue
            yield at, pluck(midi_hz(m), int(2.2 * SR), r, tone) * 0.065 * accent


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


def rain(at, seconds, amount):
    """A distant wash under small, independently placed impacts. Schedule
    complete tails past the block in the same buffer as instrumental notes.
    """
    r = rng_for("rain", int(at))
    count = round(seconds * BED_SR)
    tail = int(0.2 * BED_SR)
    t = np.arange(count + tail) / BED_SR
    # Crossfade independent curtains of distant rain. The gusts have no
    # relation to the two-second clock or to the harmonic swells.
    u = at % 10800 + t
    gust = 0.65 + 0.22 * np.sin(math.tau * u / 47) + 0.13 * np.sin(math.tau * u / 17)
    wash = lp1(lp1(r.standard_normal((2, len(t))), 0.58), 0.58)
    ramp = np.sin(np.linspace(0, np.pi / 2, tail))
    wash[:, :tail] *= ramp
    wash[:, -tail:] *= ramp[::-1]
    field = wash * (0.078 * gust)
    for _ in range(r.poisson(seconds * (8 + 27 * gust[count // 2]))):
        i = int(r.integers(count))
        near = r.random() ** 3
        pan = r.uniform(-0.9, 0.9)
        # Larger, closer drops have a lower body and a wider, brighter splash.
        f = r.uniform(770, 2750) / (1 + 0.72 * near)
        decay = r.uniform(0.004, 0.013) * (1 + 0.85 * near)
        dt = t[:int(8 * decay * BED_SR)]
        phase = math.tau * f * (dt - 0.0011 * (1 - np.exp(-dt / 0.004)))
        splash = lp1(r.standard_normal(len(dt)), 0.65 - 0.42 * near)
        drop = np.sin(phase) * 0.48 + splash * np.exp(-dt / 0.006)
        drop *= (1 - np.exp(-dt / 0.0008)) * np.exp(-dt / decay) * (0.09 + 0.45 * near)
        field[0, i:i + len(dt)] += drop * (1 - pan)
        field[1, i:i + len(dt)] += drop * (1 + pan)
    fade = np.clip(np.minimum(u, 10800 - u) / 38, 0, 1)
    return resample_poly(field * (amount * fade), 4, 1, axis=1)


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


MOTIF_FLOOR = 65  # F4 keeps the lowest notes clear of the pad (see NOTES.md)
# Pairs of melodic contours and rhythms in eighths. A single distinctive
# interval and its placement in the rhythm are the part to remember.
CELLS = (
    ((0, 3, 2, 1, 0),    (3, 1, 2, 3, 5)),
    ((4, 3, 0, 1, 2),    (2, 1, 4, 1, 5)),
    ((2, 1, 2, 5, 4),    (1, 1, 3, 2, 5)),
    ((0, 1, 4, 2),       (1, 3, 2, 5)),
    ((4, 5, 4, 1, 0),    (3, 1, 1, 3, 4)),
    ((2, 4, 3, 0, 1, 2), (3, 2, 1, 2, 1, 5)),
)
# The first pair teaches the tune. After the middle silence, the reflection
# comes back before the original does. The last word is only the opening.
ENTRIES = (
    (0, "statement"), (40, "statement"), (220, "sequence"), (390, "fragment"),
    (575, "statement"), (785, "augmented"), (1020, "sequence"), (1240, "fragment"),
    (1350, "fragment"), (1510, "augmented"),
    (2030, "inversion"), (2200, "inversion"), (2380, "retrograde"),
    (2560, "sequence"), (2700, "augmented"), (2860, "statement"),
    (3130, "statement"), (3330, "fragment"),
)


@lru_cache(maxsize=48)
def _entries(hour):
    # Vary which of the three answers crowns the first swell. Keep the
    # return in its original order so the listener can anticipate it.
    entries = list(ENTRIES)
    answers = [v for _, v in entries[5:8]]
    rng_for("development", hour).shuffle(answers)
    entries[5:8] = [(t, v) for (t, _), v in zip(entries[5:8], answers)]
    return tuple(entries)


def motif(mv):
    r = rng_for("motif", mv["hour"])
    degrees, lengths = CELLS[int(r.integers(len(CELLS)))]
    return {"degrees": list(degrees), "durs": list(lengths)}


def motif_notes(mv, deg, n_th):
    """Return (variation, [(MIDI, start, length)]) in eighth notes."""
    m = motif(mv)
    entries = _entries(mv["hour"])
    var = entries[n_th][1]
    d, ln = m["degrees"], m["durs"]
    if var == "inversion":
        d = [2 * d[0] - x for x in d]
    if var in ("sequence", "inversion"):
        # Resolve onto the local root, keeping all the internal intervals.
        d = [x + deg - d[-1] for x in d]
    elif var == "retrograde":
        d, ln = d[::-1], ln[:-1][::-1] + ln[-1:]
    elif var == "augmented":
        ln = [x * 2 for x in ln]
    elif var == "fragment":
        # Shorten the question each time until only two notes are left.
        count = sum(v == "fragment" for _, v in entries[:n_th])
        size = max(2, len(d) - 1 - count)
        d, ln = d[:size], ln[:size - 1] + [4]
    sc = SCALES[mv["scale"]]
    pitches = [mv["root"] + sc[x % 7] + 12 * (x // 7) for x in d]
    base = 12 * math.ceil((MOTIF_FLOOR - min(pitches)) / 12)
    notes, at = [], 0
    for pitch, length in zip(pitches, ln):
        notes.append((base + pitch, at, length))
        at += length
    return var, notes


def motif_slots(mv, avoid=()):
    """Find a nearby entrance that fits both sides of the pad crossfade.
    Keep clear of the whole sung line, including its possible overhang.
    """
    L = mv["slot"]
    last = _last_pad(L)
    r = rng_for("entrances", mv["hour"])
    out = []
    for index, (seconds, _) in enumerate(_entries(mv["hour"])):
        if index == 1:
            seconds += out[0] * L
        elif index:
            seconds += r.uniform(-25, 25)
        want = max(1, round(seconds / L))
        start = max(1, want - 2, out[-1] + 1 if out else 1)
        candidates = []
        for i in range(start, last):
            if i in avoid or i - 1 in avoid:
                continue
            degree, current = chord_for(mv, i)
            _, line = motif_notes(mv, degree, index)
            duration = (2 + sum(length for _, _, length in line)) * 30 / mv["bpm"] + 0.6
            if duration > L and i + 1 in avoid:
                continue
            if i * L + duration > last * L:
                break
            previous = chord_for(mv, i - 1)[1]
            fit = int(line[0][0] % 12 in {m % 12 for m in previous})
            fit += int(line[-1][0] % 12 in {m % 12 for m in current})
            candidates.append((abs(i - want) - 1.25 * fit, i))
            if i >= want + 2:
                break
        if not candidates:
            break
        out.append(min(candidates)[1])
    return out


# A path can start where the last one left a question. The first field is an
# optional bass pedal. Degrees are zero based, including the cadence tones.
PHRASES = (
    (0,    (0, 3, 5, 3, 0)),                 # a plagal answer over the tonic
    (None, (0, 2, 5, 1, 4, 5)),              # deceptive
    (None, (5, 2, 3, 0, 1, 4, 2)),
    (None, (3, 1, 5, 2, 3, 1, 4)),           # leave the dominant open
    (4,    (2, 0, 4, 2, 0, 4)),
    (None, (1, 3, 0, 2, 5, 3, 1, 4, 0)),
    (None, (2, 5, 1, 6, 3, 5, 2, 1)),
    (0,    (5, 3, 0, 5, 3, 0)),
    (None, (5, 1, 3, 6, 4, 2, 5, 1, 3, 4, 5)),
)
# Opening, departure, suspension, second crest, receding. In the middle
# the bass stands still for entire phrases and the attacks almost disappear.
ROUTES = ((0, 1, 3, 5), (1, 2, 3, 6, 8), (0, 4, 7), (2, 3, 5, 6, 8), (0, 5, 7))
OVERLAP = 0.6


def _voicing(pcs, previous):
    pool = [m for m in range(45, 73) if m % 12 in pcs]

    def cost(v):
        steps = sum((a - b) ** 2 for a, b in zip(previous, v))
        return steps + 10 * len(set(previous) - set(v)) + (sum(v) / 4 - 58) ** 2

    return min((tuple(pool[k:k + 4]) for k in range(len(pool) - 3)), key=cost)


def _opening(mv):
    sc = SCALES[mv["scale"]]
    return _voicing({(mv["root"] + sc[d]) % 12 for d in (0, 2, 4, 6)}, (50, 55, 60, 65))


def _bridge(scale, previous, target):
    """Work backwards from the incoming register. Hold at least two voices
    literally still, and let the others resolve by at most a whole tone.
    Borrow from the new key only where the old one cannot provide the pivot.
    """
    options = [[m] + [p for p in range(m - 2, m + 3) if p != m and p % 12 in scale] for m in target]
    best = None
    for v in product(*options):
        held = sum(a == b for a, b in zip(v, target))
        if held < 2 or tuple(sorted(v)) != v or len({m % 12 for m in v}) != 4:
            continue
        borrowed = sum(m % 12 not in scale for m in v)
        motion = sum((a - b) ** 2 for a, b in zip(previous, v))
        cluster = sum(b - a == 1 for a, b in zip(v, v[1:]))
        for d, bass in enumerate(scale):
            intervals = {(m - bass) % 12 for m in v}
            if 0 not in intervals:
                continue
            # Prefer a supporting fifth and keep a flat ninth out of the bass.
            cost = (motion + 42 * borrowed - 8 * held - 9 * (7 in intervals)
                    + 18 * (1 in intervals) + 18 * cluster)
            choice = (cost, d, v)
            if best is None or choice < best:
                best = choice
    _, degree, pitches = best
    return degree, pitches


def _last_pad(slot):
    """A fractional slot shorter than its attack shares the penultimate pad."""
    last = math.ceil(3600 / slot) - 1
    return last - int(3600 - last * slot < OVERLAP * slot)


@lru_cache(maxsize=48)
def _score(hour, root, mode, slot):
    """Small immutable hour plan. Any seek can recover the same continuous
    voice leading, including across phrase lines, without rendering a prelude.
    Rows are (chord degree, voicing, bass degree, position within phrase).
    """
    scale = tuple((root + s) % 12 for s in SCALES[mode])
    r = rng_for("form", hour)
    last = _last_pad(slot)
    rows = []
    previous = (50, 55, 60, 65)
    route = -1
    while len(rows) < last:
        minute = len(rows) * slot / 60
        section = sum(minute >= t for t in (10, 26, 34, 49))
        routes = [p for p in ROUTES[section] if p != route]
        route = int(r.choice(routes)) if rows else 0
        pedal, degrees = PHRASES[route]
        for pos, d in enumerate(degrees):
            if len(rows) == last:
                break
            # Sidestep the diminished triad. A sixth or ninth opens the
            # upper part in transit. Pedals stay under the moving voices.
            if (scale[(d + 4) % 7] - scale[d]) % 12 == 6:
                d = (d + 2) % 7
            colour = 6 if not rows or pos == len(degrees) - 1 else int(r.choice((5, 6, 6, 8)))
            pcs = {scale[(d + k) % 7] for k in (0, 2, 4, colour)}
            notes = _voicing(pcs, previous)
            rows.append((d, notes, d if pedal is None else pedal, pos))
            previous = notes
    d, notes = _bridge(scale, previous, _opening(movement(hour + 1)))
    rows.extend([(d, notes, d, 0)] * (math.ceil(3600 / slot) - last))
    return tuple(rows)


def harmony(mv, slot_idx):
    return _score(mv["hour"], mv["root"], mv["scale"], mv["slot"])[slot_idx]


def chord_for(mv, slot_idx):
    degree, notes, _, _ = harmony(mv, slot_idx)
    return degree, list(notes)


def bloom(mv, i):
    """A slow double arch, with different small swells riding it each hour."""
    t = i * mv["slot"]
    minute = t / 60
    arc = np.interp(minute, [0, 7, 13, 21, 26, 30, 34, 42, 47, 53, 60],
                   [0.12, 0.58, 0.38, 0.91, 0.42, 0.01, 0.09, 0.76, 0.94, 0.46, 0.04])
    phase = rng_for("arc", mv["hour"]).uniform(0, math.tau)
    ripples = 0.16 * math.sin(phase + math.tau * t / 241) + 0.11 * math.sin(math.tau * t / 137 + 2 * phase)
    return max(0.0, min(1.0, arc + ripples))


def pad_envelope(hold, attack, release):
    """Complementary equal-power fades with zero slope at both ends."""
    def fade(seconds):
        t = np.linspace(0, 1, int(seconds * BED_SR))
        return np.sin((np.pi / 2) * t * t * (3 - 2 * t))

    e = np.ones(int(hold * BED_SR) + int(release * BED_SR))
    a, b = fade(attack), fade(release)
    e[:len(a)], e[-len(b):] = a, b[::-1]
    return e


def _radio_sky(self, mv):
    """Display only (#1046): moon and which display cities have the sun up, recomputed once a minute.
    moonlit = the illumination the music used this hour (null when the hour is not coloured by the moon)."""
    import sky
    k = int(self.t // 60)
    if getattr(self, "_sky_k", None) != k:
        d = sky.sky(self.t)
        self._sky_k, self._sky_v = k, {"moon": d["moon"], "moonlit": mv.get("moonlit"),
                                       "sun_up": [c["city"] for c in d["cities"] if c["sun_up"]],
                                       "cities": [c["city"] for c in d["cities"]]}
    return self._sky_v


# Comms (21.12): a few times an hour a short Apollo air-to-ground transmission (NASA, public domain) comes in under the
# music like a distant radio. comms_prep.py cuts the reels into clips; comms_clips.json is the catalogue. Placement is
# seeded by the hour and avoids sung phrases and the motif; hours before COMMS_FROM are unchanged, so old replays hold.
COMMS_FROM = 499406                              # 2026-12-21 14:00 UTC
COMMS_UNTIL = 499447                             # 2026-12-23 07:00 UTC: switched off, the entries were too abrupt
COMMS_RATE = {"deep-night": 2, "before-dawn": 3, "dawn": 2, "morning": 3, "noon": 3,
              "afternoon": 3, "dusk": 3, "night": 3}
COMMS_DP = {k: v * 1.0 for k, v in VOICE_DP.items()}   # level with the singer, mostly dry
_COMMS = None


def comms_catalogue():
    global _COMMS
    if _COMMS is None:
        import json
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "comms_clips.json")
        _COMMS = json.load(open(p)) if os.path.exists(p) else {"clips": []}
        _COMMS["sha256"] = hashlib.sha256(json.dumps(_COMMS["clips"], sort_keys=True).encode()).hexdigest()
    return _COMMS


def comms_plan(hour, vslots, mslots):
    """{slot: clip} for this hour: COMMS_RATE transmissions, one per equal window of the hour, each on a slot whose
    span (clip length plus a slot of air) touches no sung phrase or motif."""
    if not COMMS_FROM <= hour < COMMS_UNTIL or STATION:
        return {}
    clips = comms_catalogue()["clips"]
    if not clips:
        return {}
    mv = movement(hour)
    L = mv["slot"]
    nslots = int(math.ceil(3600 / L))
    k = COMMS_RATE[mv["daypart"]]
    r = rng_for("comms", hour)
    busy = set(vslots) | set(mslots)
    plan, lo = {}, 2
    for w in range(k):
        hi = 2 + (nslots - 4) * (w + 1) // k
        clip = clips[int(r.integers(len(clips)))]
        span = int(math.ceil((clip["seconds"] + 0.3 * L) / L)) + 1
        options = [i for i in range(lo, max(lo, hi - span))
                   if not any(j in busy for j in range(i - 1, i + span + 1))]
        if options:
            i = int(options[int(r.integers(len(options)))])
            plan[i] = clip
        lo = hi
    return plan


class Radio:
    """Renders audio in blocks. Events are scheduled by absolute UTC time and written whole into
    a future buffer, so long tails overlap naturally."""

    def __init__(self, t0, skip_voice=()):
        self.skip_voice = set(map(tuple, skip_voice))   # (hour, slot) phrases the live station did not have ready
        self.t = float(t0)              # absolute time of the next sample to emit
        # Even a merged final pad can span at most (1 + 2 * OVERLAP)
        # times the longest slot, plus the scheduler's four seconds of lead.
        self.buf = np.zeros((2, SR * 90))
        self.used = 0
        self.done_slots = set()
        self.rev_tail = np.zeros((2, 0))
        self.ir_key = None
        self.now = {}
        self.wind_state = np.zeros(2)
        self.dc_state = np.zeros((2, 1))
        self.output_dc = np.zeros((2, 1))
        self.fol_e, self.fol_g = [], None      # follower: last block energies, previous block gain (dB)
        self.vslots, self.voice_events, self.voice_missed = {}, [], []
        self.mslots, self.motif_events = {}, []
        self.cslots, self.comms_events = {}, []
        self.dry = np.zeros((2, SR * 90))   # comms: mostly past the reverb, so the words stay clear
        self.dry_used = 0
        self.hall = self.prefetch = None

    def _warm_args(self, hour, i):
        """everything warm.pad needs to know about a slot, or None"""
        mv = movement(hour)
        L, last = mv["slot"], _last_pad(mv["slot"])
        if i > last:
            hour, i = hour + 1, 0
            mv = movement(hour)
            L, last = mv["slot"], _last_pad(mv["slot"])
        if not warm_hour(hour):
            return None
        hold = 3600 - i * L if i == last else L
        release = OVERLAP * (movement(hour + 1)["slot"] if i == last else L)
        _, notes, bass_deg, _ = harmony(mv, i)
        bass = 36 + (mv["root"] + SCALES[mv["scale"]][bass_deg]) % 12
        n = int(hold * BED_SR) + int(release * BED_SR)
        light = DAYLIGHT.get(mv["daypart"], 0.0)
        return (hour, i), tuple(notes), bass, L, 2 * n, mv["bright"], bloom(mv, i), light, 1.0

    def _ir(self, secs):
        key = secs
        if self.ir_key != key:
            r = rng_for("ir", key)
            n = int(secs * SR)
            tt = np.arange(n) / SR
            dec = np.exp(-tt * 6.9 / secs)
            # First the side walls, then a dark diffuse field. Keep direct
            # sound clear of the first reflection, especially on the lead.
            buildup = np.clip((tt - 0.026) / 0.062, 0, 1)
            ir = lp1(r.standard_normal((2, n)) * dec * buildup, 0.64)
            ir /= np.sqrt((ir ** 2).sum(axis=1, keepdims=True))
            scale = (0.85 + 0.04 * secs) * SR / 1000
            for left, right, gain in ((13, 19, 0.36), (31, 27, 0.29), (43, 56, 0.19), (73, 64, 0.12)):
                # Successive reflections lose more high frequencies.
                kernel = np.exp(-np.arange(32) / (0.9 + left / 32))
                kernel *= gain / kernel.sum()
                for channel, delay in enumerate((left, right)):
                    start = round(scale * delay)
                    ir[channel, start:start + len(kernel)] += kernel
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
            last = _last_pad(L)
            first = max(0, int((self.t - self.buf.shape[1] / SR - hour * 3600) // L))
            for i in range(first, last + 1):
                st = hour * 3600 + i * L
                if st > until:
                    break
                hold = 3600 - i * L if i == last else L
                if (hour, i) in self.done_slots:
                    continue
                release = OVERLAP * (movement(hour + 1)["slot"] if i == last else L)
                if st + max(hold + release, 40) < self.t:
                    continue
                self.done_slots.add((hour, i))
                if hour not in self.vslots:
                    self.vslots = {k: v for k, v in self.vslots.items() if k >= hour - 1}
                    self.mslots = {k: v for k, v in self.mslots.items() if k >= hour - 1}
                    self.vslots[hour] = (set(voice.phrase_slots(hour)) if not STATION or STATIONS[STATION]["voice"]
                                         else set())
                    self.mslots[hour] = motif_slots(mv, self.vslots[hour])
                    self.cslots = {k: v for k, v in self.cslots.items() if k >= hour - 1}
                    self.cslots[hour] = comms_plan(hour, self.vslots[hour], self.mslots[hour])
                # On a cold seek only a cached vocal may outlive the pad.
                # The longest augmented melody ends within 1.6 slots.
                if st + hold + release < self.t:
                    self._voice(hour, i, st, L)
                    self._comms(hour, i, st, L)
                    continue
                r = rng_for("pad", hour, i)
                deg, voicing, bass_deg, pos = harmony(mv, i)
                notes = list(voicing)
                arc = bloom(mv, i)
                e = pad_envelope(hold, OVERLAP * L, release)
                n = len(e)
                tt = np.arange(n) / BED_SR
                sig = np.zeros((2, n))
                hot = warm_hour(hour)
                if hot:
                    import warm
                    if self.prefetch is None:        # cold start: the pads already sounding are made side by side
                        self.prefetch = warm.PADS
                        for k in range(i, min(last, int((until - hour * 3600) // L)) + 1):
                            self.prefetch.ask(*self._warm_args(hour, k))
                    x = self.prefetch.take(*self._warm_args(hour, i))
                    self._add(st, warm.up(x * np.interp(np.arange(2 * n) / 2, np.arange(n), e)[:, None]))
                    coming = self._warm_args(hour, i + 1)
                    if coming:
                        self.prefetch.ask(*coming)
                for m in () if hot else notes:
                    sig += pad_voice(midi_hz(m), tt, mv, r, arc, st) * 0.055
                bass = 36 + (mv["root"] + SCALES[mv["scale"]][bass_deg]) % 12
                bass_hz = midi_hz(bass)
                b = np.sin(math.tau * (bass_hz * tt + (st * bass_hz) % 1)) * 0.065
                sig += np.stack([b, b]) * (0.35 if hot else 1)
                light = DAYLIGHT.get(mv["daypart"], 0.0)
                cut = math.exp(-math.tau * (175 + 490 * mv["bright"] + 140 * arc + 420 * light) / BED_SR)
                sig = lp1(sig, cut) * (1.35 + 1.25 * mv["bright"])
                # At the threshold leave the sustained voices and their room alone.
                activity = 0.0 if i == last else min(1.0, arc * 1.6)
                if pos == 0:
                    activity *= 0.55
                if i in self.mslots[hour] or i in self.vslots[hour]:
                    activity *= 0.22
                nb = r.poisson(mv["bell_rate"] * L * (0.14 + arc) * activity)
                for j in range(nb):
                    bt = st + r.uniform(0, L)
                    d = int(r.integers(0, 10))
                    m = notes[d % 4] + (24 if d >= 8 else 12)
                    if hot:
                        self._add(bt, warm.glint(m, r) * r.uniform(0.10, 0.22))
                        continue
                    self._add(bt, bell(midi_hz(m), int(4 * SR), r) * r.uniform(0.04, 0.09))
                # sub-bass drone on the root; at night the ears get slightly different
                # frequencies (a binaural beat of mv["beat"] Hz, felt on headphones)
                if mv["sub"] > 0:
                    f = midi_hz(bass - 12)
                    f = f * 2 if f < 30 else f
                    am = 0.75 + 0.25 * np.sin(2 * np.pi * r.uniform(0.04, 0.1) * tt)
                    fifth = 0.3 * np.sin(math.tau * (1.5 * f * tt + (st * 1.5 * f) % 1))
                    sl = np.sin(math.tau * (f * tt + (st * f) % 1)) + fifth
                    right = f + mv["beat"]
                    sr_ = np.sin(math.tau * (right * tt + (st * right) % 1)) + fifth
                    sig += np.stack([sl, sr_]) * am * mv["sub"] * 0.75 * (0.6 if hot else 1)
                if mv["shimmer"] > 0:
                    sig += harmonics(notes, tt, mv, r, arc) * (0.5 if hot else 1)
                self._add(st, resample_poly(sig * e, 4, 1, axis=1))
                beat = 60.0 / mv["bpm"]
                if mv["pluck"] > 0 and activity:
                    for offset, string in pluck_line(notes, mv, arc, activity, r):
                        self._add(st + offset, string)
                # soft pulse: a muffled kick on every beat, quieter off the one
                if mv["pulse"] > 0 and activity:
                    kk = kick(int(0.6 * SR), r)
                    for k in range(int(L / beat)):
                        if arc < 0.2 or (k // 8) % 4 == 3:
                            continue
                        self._add(st + k * beat, kk * mv["pulse"] * activity * (0.11 if k % 4 == 0 else 0.07))
                # a sung phrase (CHIMERA voice, rendered ahead by voice_worker.py); skipped if not ready
                self._voice(hour, i, st, L)
                self._comms(hour, i, st, L)
                self._motif(hour, mv, i, st, deg, beat)
                # birds at dawn
                if mv["birds"] > 0:
                    for _ in range(r.poisson(mv["birds"] * activity * L / 8)):
                        self._add(st + r.uniform(0, L), bird(r) * r.uniform(0.008, 0.02))
                self.done_slots = {k for k in self.done_slots if k[0] >= hour - 1}

    def _motif(self, hour, mv, slot, st, deg, beat):
        ms = self.mslots[hour]
        if slot not in ms:
            return
        r = rng_for("motif-play", hour, slot)
        index = ms.index(slot)
        var, notes = motif_notes(mv, deg, index)
        e8 = beat / 2
        at0 = st + e8 * 2
        gain = MOTIF_GAIN.get(mv["daypart"], 0.05)
        prev = None   # (midi, start offset in samples, length, ph0, t0) of the last lead note
        # The answering line sits just across the centre from the call.
        pan = (-1 if index % 2 else 1) * (0.24 if var == "fragment" else 0.12)
        placement = np.array([[1 - pan], [1 + pan]]) / math.sqrt(1 + pan * pan)
        for j, (m, a, l) in enumerate(notes):
            # Lift the finger a little sooner between close neighbours.
            # Keep the long ring for the cadence or a re-struck pitch.
            interval = abs(notes[j + 1][0] - m) if j + 1 < len(notes) else 0
            ring = 0.6 if interval == 0 else 0.12 if interval <= 2 else 0.22
            at, n = at0 + a * e8, int((l * e8 + ring) * SR)
            off = int(round((at - self.t) * SR))      # the sample _add will place it at
            ph0 = t0 = 0.0
            if prev and prev[0] == m and 0 < off - prev[1] < prev[2]:
                # a re-struck pitch while the last note still rings: continue its carrier and vibrato clock,
                # so the two add in phase instead of cancelling (8 of 25 pitches dipped with a phase reset)
                ph0, t0 = lead_continue(midi_hz(m), off - prev[1], prev[3], prev[4])
            velocity = (1.0 if j == 0 else 0.87 if j == len(notes) - 1 else 0.76 + 0.05 * min(4, l))
            # Start with the established attack. As the breath tails away,
            # crossfade to a darker sound with its cutoff tracking the pitch.
            hz = midi_hz(m)
            if warm_hour(hour):
                import warm
                y = warm.tune(mv["daypart"], m, n / SR, r)
                self._add(at + float(r.uniform(-0.012, 0.012)), y * (3.0 * gain * velocity) * placement)
                prev = None
                continue
            note = lead(hz, n, r, ph0, t0)
            body = lp1(note, math.exp(-math.tau * 1.2 * hz / SR))
            note = body + (note - body) * np.exp((-1.8 / SR) * np.arange(n))
            self._add(at, note * (gain * velocity) * placement)
            prev = (m, off, n, ph0, t0)
        end = at0 + sum(l for _, _, l in notes) * e8
        self.motif_events = [e for e in self.motif_events if e[1] > self.t - 5] + [
            (at0, end, {"variation": var, "notes": [NOTE[m % 12] + str(m // 12 - 1) for m, _, _ in notes],
                        "appearance": index + 1, "of": len(ms)})]

    def _voice(self, hour, slot, st, L):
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

    def _comms(self, hour, slot, st, L):
        clip = self.cslots.get(hour, {}).get(slot)
        if clip is None:
            return
        f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "comms", "clips", clip["id"] + ".npy")
        try:
            x = np.load(f).astype(np.float64)
        except Exception:
            return
        mv = movement(hour)
        r = rng_for("comms-pan", hour, slot)
        pan = float(r.uniform(-0.35, 0.35))
        at = st + L * 0.3
        g = COMMS_DP.get(mv["daypart"], 0.4)
        sig = np.stack([x * (1 - pan), x * (1 + pan)]) * g / math.sqrt(1 + pan * pan)
        self._add(at, sig * 0.25)                     # a little of it in the room
        off = int(round((at - self.t) * SR))
        if off < 0:
            sig, off = sig[:, -off:], 0
        end = min(off + sig.shape[1], self.dry.shape[1])
        if end > off:
            self.dry_used = max(self.dry_used, end)
            self.dry[:, off:end] += sig[:, : end - off]
        self.comms_events = [e for e in self.comms_events if e[1] > self.t - 5] + [
            (at, at + len(x) / SR, {"mission": clip["mission"], "clip": clip["id"],
                                    "source": comms_catalogue().get("source"),
                                    "offset_in_reel_s": clip["offset_s"]})]

    def _room(self, out, n, mv):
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
        return wet[:, :n]

    def render(self, secs=2.0):
        n = int(secs * SR)
        self._schedule(self.t + secs + 2)
        mv = movement(int(self.t // 3600))
        if mv["rain"] > 0:
            self._add(self.t, rain(self.t, secs, mv["rain"]))
        out = self.buf[:, :n].copy()
        # Shift only the scheduled audio, leaving the unused buffer untouched.
        remaining = max(0, self.used - n)
        self.buf[:, :remaining] = self.buf[:, n:self.used]
        self.buf[:, remaining:self.used] = 0
        self.used = remaining
        # Crossfade the wind level while the previous movement releases.
        r = rng_for("noise", int(self.t))
        since = self.t - mv["hour"] * 3600
        wind = mv["noise"]
        if since < 30:
            old = movement(mv["hour"] - 1)["noise"]
            wind = old + (wind - old) * np.minimum(1, (since + np.arange(n) / SR) / 30)
        nz = r.standard_normal((2, n)) * wind
        from scipy.signal import lfilter
        nz, state = lfilter([0.02], [1, -0.98], nz, axis=1, zi=self.wind_state[:, None])
        self.wind_state = state[:, 0]
        out += nz
        # reverb (overlap-add with carried tail)
        if warm_hour(mv["hour"]):
            import warm
            self.hall = self.hall or warm.Hall()
            wet = self.hall(out, int(round(self.t * SR)), mv["rev"])
            k = min(self.rev_tail.shape[1], n)       # what the old room still holds at the change of sound
            wet[:, :k] += self.rev_tail[:, :k]
            self.rev_tail = self.rev_tail[:, k:]
        else:
            wet = self._room(out, n, mv)
        mix = 0.55 * out + 0.45 * wet[:, :n]
        if self.dry_used:
            mix += self.dry[:, :n]
            rem = max(0, self.dry_used - n)
            self.dry[:, :rem] = self.dry[:, n:self.dry_used]
            self.dry[:, rem:self.dry_used] = 0
            self.dry_used = rem
        # Reject wind and droplet DC while retaining the lowest drone.
        pole = math.exp(-math.tau * 14 / SR)
        mix, self.dc_state = lfilter([1, -1], [1, -pole], mix, axis=1, zi=self.dc_state)
        mix = mix * trim_gain(self.t + np.arange(n) / SR)
        if warm_hour(mv["hour"]):
            mix = mix * warm_gain(self.t + np.arange(n) / SR, mv["hour"])
        self.pre_follower = mix if getattr(self, "keep_pre", False) else None
        self.fol_e = (self.fol_e + [block_energy(mix)])[-FOLLOW_WIN:]
        lvl = -0.691 + 10 * math.log10(sum(self.fol_e) / len(self.fol_e) + 1e-12)
        g = float(np.clip(FOLLOW_S * (FOLLOW_TARGET_DB[mv["daypart"]] - lvl), -FOLLOW_CLAMP, FOLLOW_CLAMP))
        g0 = g if self.fol_g is None else self.fol_g
        self.fol_g = g
        env = 10 ** (np.linspace(g0, g, n, endpoint=False) / 20)
        mix = np.tanh(mix * 1.2 * env) * 0.8
        # Asymmetric waveforms can regain a small DC bias in tanh.
        pole = math.exp(-math.tau * 3 / SR)
        mix, self.output_dc = lfilter([1, -1], [1, -pole], mix, axis=1, zi=self.output_dc)
        si = int((self.t - mv["hour"] * 3600) // mv["slot"])
        ch = chord_for(mv, si)[1]
        if getattr(self, "_rev_hour", None) != mv["hour"]:
            self._rev_hour, self._rev = mv["hour"], manifest(mv["hour"])[1]
        h0 = mv["hour"] * 3600
        self.now = {"t": self.t, "movement": mv["name"], "key": mv["key"], "chord": [NOTE[m % 12] for m in ch],
                    "slot_seconds": round(mv["slot"], 4), "reverb_seconds": round(mv["rev"], 1),
                    "brightness": round(mv["bright"], 2), "daypart": mv["daypart"], "daypart_title": mv["daypart_title"],
                    "bpm": round(mv["bpm"]), "binaural_beat_hz": round(mv["beat"], 1) if mv["sub"] > 0 else 0,
                    "layers": [k for k in ("sub", "shimmer", "pluck", "pulse", "birds", "rain") if mv[k] > 0] + ["pad", "bells"] + (["wind"] if mv["noise"] > 0 else []) + (["moonlight"] if mv.get("moonlit") else []),
                    "cover": "/covers/" + mv["daypart"] + ".jpg", "next_movement_utc": (mv["hour"] + 1) * 3600,
                    "movement_started_utc": h0, "elapsed_in_movement": round(self.t - h0, 1),
                    "slot_index": si, "slot_started_utc": round(h0 + si * mv["slot"], 3),
                    "next_slot_utc": round(min(h0 + (si + 1) * mv["slot"], h0 + 3600), 3),
                    "loudness_follower_db": round(self.fol_g, 2), "render_revision": self._rev, "manifest": "/manifest/%d.json" % mv["hour"],
                    "voice": next(({**e[2], "started_utc": round(e[0], 1), "ends_utc": round(e[1], 1)}
                                   for e in self.voice_events if e[0] <= self.t < e[1]), None),
                    "motif": next(({**e[2], "started_utc": round(e[0], 1), "ends_utc": round(e[1], 1)}
                                   for e in self.motif_events if e[0] <= self.t < e[1]), None),
                    "comms": next(({**e[2], "started_utc": round(e[0], 1), "ends_utc": round(e[1], 1),
                                    "credit": "NASA Apollo air-to-ground audio, public domain"}
                                   for e in self.comms_events if e[0] <= self.t < e[1]), None),
                    "voice_engine": "CHIMERA physical-model voice (MIT)", "sky": self._sky(mv)}
        if STATION:
            self.now["station"] = {"id": STATION, "title": STATIONS[STATION]["title"], "about": STATIONS[STATION]["about"]}
            self.now["voice_engine"] = None
        self.t += secs
        return mix


import voice  # noqa: E402  (voice imports synth's helpers)
Radio._sky = _radio_sky
