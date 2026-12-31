"""New Year's midnights: one quiet bell each time another part of the world enters the new year.

From 31 December 10:00 UTC (Kiritimati) to 1 January 11:00 UTC (Pago Pago) local midnight arrives at 37 different
moments, some of them on the half or quarter hour. At each one a single soft bell is struck, answered once by a
fainter one an octave up. The notes sink slowly over the 25 hours and are always taken from the harmony that is
sounding, so the bell belongs to the programme it falls into.

A pure function of the clock: no log, no network. replay.py calls mix() too, so a replayed moment has its bell.
Longwave Sleep does not ring. Offsets are those in force on 1 January 2027 (tests/midnights.py checks each against
the IANA time zone database); uninhabited zones are left out.
"""
import calendar, math, os

import numpy as np

from synth import SR, harmony, midi_hz, movement, rng_for

ON = not os.environ.get("RADIO_STATION")
GAIN = 0.04                   # before levelling, see LEVELS (0.10 with the plain-sine sound before 29.12)
# each bell against the music it falls into, dB, measured 30.12 at GAIN 0.04 with no trim (tests/midnights.py 0 .. 36); every one is brought to AIM.
# Measure again (LEVELS all = AIM) when the sound of the station or GAIN changes.
AIM = -12.0
LEVELS = [-11.7, -9.2, -10.6, -11.1, -12.3, -10.8, -12.1, -11.8, -13.8, -12.0, -9.4, -10.8, -12.7, -11.2, -12.2, -13.6,
          -13.6, -9.8, -14.3, -12.4, -12.1, -12.2, -11.5, -12.0, -10.9, -11.3, -6.5, -6.3, -14.9, -6.4, -7.3, -16.5,
          -16.4, -13.9, -14.1, -14.5, -13.3]
# 31.12: AIM compares whole-band levels, but a bell takes a note already in the chord, and some were masked by it (the first
# two on air stood out in 49% and 28% of the 4 s after the strike). dB added to bring each to 75% (capped at +10: Sao Paulo reaches 61%, New York 67%), measured
# per ERB-wide band by lab/radio/tests/bell_masking.py. The first two had already rung and stay as they aired, for replay.
RAISE = [0, 0, 0, 2, 0, 0, 0, 1, 0, 4, 4, 0, 3, 9, 5, 4, 0, 0, 0,
         1, 0, 0, 5, 0, 1, 7, 10, 8, 7, 10, 9, 3, 6, 0, 5, 1, 10]
RING = 11.0                   # seconds of one stroke
ANSWER = (5.0, 0.4)           # the fainter second stroke: seconds later, share of the first
SHOW = 180                    # seconds the display names the places
HIGH, LOW = 74, 57            # MIDI: where the slow descent starts and ends

# minutes east of UTC, places entering the year (first one names the zone), IANA names used by the test
ZONES = [
    (840, "Kiritimati", ["Pacific/Kiritimati"]),
    (825, "the Chatham Islands", ["Pacific/Chatham"]),
    (780, "Auckland, Apia and Nukuʻalofa", ["Pacific/Auckland", "Pacific/Apia", "Pacific/Tongatapu"]),
    (720, "Suva, Tarawa and Kamchatka", ["Pacific/Fiji", "Pacific/Tarawa", "Asia/Kamchatka"]),
    (660, "Sydney, Honiara and Nouméa", ["Australia/Sydney", "Pacific/Guadalcanal", "Pacific/Noumea"]),
    (630, "Adelaide", ["Australia/Adelaide"]),
    (600, "Brisbane, Port Moresby and Vladivostok", ["Australia/Brisbane", "Pacific/Port_Moresby", "Asia/Vladivostok"]),
    (570, "Darwin", ["Australia/Darwin"]),
    (540, "Tokyo, Seoul and Dili", ["Asia/Tokyo", "Asia/Seoul", "Asia/Dili"]),
    (525, "Eucla", ["Australia/Eucla"]),
    (480, "Manila, Singapore and Perth", ["Asia/Manila", "Asia/Singapore", "Australia/Perth"]),
    (420, "Bangkok, Jakarta and Novosibirsk", ["Asia/Bangkok", "Asia/Jakarta", "Asia/Novosibirsk"]),
    (390, "Yangon and the Cocos Islands", ["Asia/Yangon", "Indian/Cocos"]),
    (360, "Dhaka, Thimphu and Bishkek", ["Asia/Dhaka", "Asia/Thimphu", "Asia/Bishkek"]),
    (345, "Kathmandu", ["Asia/Kathmandu"]),
    (330, "Mumbai and Colombo", ["Asia/Kolkata", "Asia/Colombo"]),
    (300, "Karachi, Tashkent and Almaty", ["Asia/Karachi", "Asia/Tashkent", "Asia/Almaty"]),
    (270, "Kabul", ["Asia/Kabul"]),
    (240, "Dubai, Tbilisi and Mauritius", ["Asia/Dubai", "Asia/Tbilisi", "Indian/Mauritius"]),
    (210, "Tehran", ["Asia/Tehran"]),
    (180, "Nairobi, Istanbul and Moscow", ["Africa/Nairobi", "Europe/Istanbul", "Europe/Moscow"]),
    (120, "Kyiv, Athens and Johannesburg", ["Europe/Kyiv", "Europe/Athens", "Africa/Johannesburg"]),
    (60, "Lagos, Paris and Berlin", ["Africa/Lagos", "Europe/Paris", "Europe/Berlin"]),
    (0, "Accra, London and Reykjavik", ["Africa/Accra", "Europe/London", "Atlantic/Reykjavik"]),
    (-60, "the Azores and Cape Verde", ["Atlantic/Azores", "Atlantic/Cape_Verde"]),
    (-120, "Nuuk and Fernando de Noronha", ["America/Nuuk", "America/Noronha"]),
    (-180, "São Paulo, Buenos Aires and Montevideo", ["America/Sao_Paulo", "America/Argentina/Buenos_Aires", "America/Montevideo"]),
    (-210, "St. John's", ["America/St_Johns"]),
    (-240, "Halifax, Caracas and La Paz", ["America/Halifax", "America/Caracas", "America/La_Paz"]),
    (-300, "New York, Lima and Bogotá", ["America/New_York", "America/Lima", "America/Bogota"]),
    (-360, "Mexico City, Chicago and Guatemala", ["America/Mexico_City", "America/Chicago", "America/Guatemala"]),
    (-420, "Denver, Phoenix and Hermosillo", ["America/Denver", "America/Phoenix", "America/Hermosillo"]),
    (-480, "Los Angeles and Tijuana", ["America/Los_Angeles", "America/Tijuana"]),
    (-540, "Anchorage", ["America/Anchorage"]),
    (-570, "the Marquesas Islands", ["Pacific/Marquesas"]),
    (-600, "Honolulu and Tahiti", ["Pacific/Honolulu", "Pacific/Tahiti"]),
    (-660, "Pago Pago and Niue", ["Pacific/Pago_Pago", "Pacific/Niue"]),
]
YEARS = (2027,)               # the offsets above were checked for these; add a year after running the test for it


def strikes():
    """[(utc second, index, year)], in order"""
    return [(calendar.timegm((y, 1, 1, 0, 0, 0)) - 60 * z[0], i, y) for y in YEARS for i, z in enumerate(ZONES)]


STRIKES = strikes()


def rings_in(hour):
    return ON and any(hour * 3600 - RING - ANSWER[0] < at < (hour + 1) * 3600 for at, _, _ in STRIKES)


def _chords(at):
    """Pitch classes of every chord heard while the bell rings: the one before (its tail), the current, the next."""
    out = []
    for s in (at - 1, at + 1, at + ANSWER[0] + 4):
        mv = movement(int(s // 3600))
        notes = harmony(mv, int((s - mv["hour"] * 3600) / mv["slot"]))[1]
        out.append({n % 12 for n in notes})
    return out


def pitch(at, i):
    """The note nearest the descent that is in most of the sounding chords and a semitone from as few as possible."""
    want = HIGH + (LOW - HIGH) * i / (len(ZONES) - 1)
    chords = _chords(at)

    def cost(m):
        rub = sum(any((m - p) % 12 in (1, 11) for p in c) for c in chords)
        return 5 * rub - 3 * sum(m % 12 in c for c in chords) + 0.5 * abs(m - want), m
    return min(range(LOW - 5, HIGH + 6), key=cost)


def stroke(m, key):
    """A round bell without the minor third of a church bell, which would argue with the major hours."""
    r = rng_for("midnight", *key)
    hz, n = midi_hz(m), int(RING * SR)
    t = np.arange(n) / SR
    out = np.zeros((2, n))
    for ratio, amp, life in ((0.5, 0.45, 4.2), (1.0, 1.0, 3.0), (1.5, 0.16, 1.9), (2.0, 0.3, 1.5), (3.0, 0.07, 0.8)):
        # two halves of a cent or so apart, one per ear: the slow beat of a cast bell
        for ch in (0, 1):
            f = hz * ratio * 2 ** ((ch - 0.5) * r.uniform(1.0, 3.0) / 1200)
            out[ch] += amp * np.sin(2 * math.pi * f * t + r.uniform(0, 0.4)) * np.exp(-t / life)
    rise, fall = int(0.03 * SR), int(1.5 * SR)
    out[:, :rise] *= np.sin(np.linspace(0, math.pi / 2, rise)) ** 2
    out[:, -fall:] *= np.cos(np.linspace(0, math.pi / 2, fall)) ** 2
    return out


def mix(radio, block):
    """Add the strokes that begin in [radio.t, radio.t + block) to the dry buffer. Call before render()."""
    if not ON:
        return []
    done = []
    for at, i, y in STRIKES:
        for late, share, up in ((0.0, 1.0, 0), (ANSWER[0], ANSWER[1], 12)):
            if radio.t <= at + late < radio.t + block:
                m = pitch(at, i) + up
                mv = movement(int(at // 3600))
                radio._add(at + late, stroke(m, (y, i, up)) * GAIN * 10 ** ((AIM - LEVELS[i] + RAISE[i]) / 20) * share * (0.8 + 0.35 * mv["bright"]))
                done.append((at + late, i, m))
    return done


def _row(at, i, y):
    off = ZONES[i][0]
    return {"places": ZONES[i][1], "utc_offset": "%s%02d:%02d" % ("-" if off < 0 else "+", abs(off) // 60, abs(off) % 60),
            "at_utc": at, "number": i + 1, "of": len(ZONES), "year": y}


def now(t):
    """For now.json: the midnight just struck and the next one; None outside the crossing (from a day before)."""
    if not ON:
        return None
    past = [s for s in STRIKES if t - SHOW < s[0] <= t]
    ahead = [s for s in STRIKES if t < s[0] <= t + 86400]
    if not past and not ahead:
        return None
    return {"struck": _row(*past[-1]) if past else None, "next": _row(*ahead[0]) if ahead else None}
