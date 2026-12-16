"""Longwave voice: sung phrases composed from the hour's movement and rendered by the CHIMERA
physical-model voice (github.com/jamesondh/chimera-vocal-synth, MIT) through its CLI.

Everything is decided by the UTC hour and slot (same seeds as synth.py), so the plan is
reproducible; the audio itself is rendered ahead of time into voice_cache/<hour>/ by
voice_worker.py and mixed in by synth.Radio if the file is there."""
import os, json, math
from synth import rng_for, movement, chord_for, SCALES, midi_hz

HERE = os.path.dirname(os.path.abspath(__file__))
# data/ is skipped by the backup: the cache is ~120 MB of re-renderable audio (backup cap, 15.12)
CACHE = os.environ.get("RADIO_VOICE_CACHE", os.path.join(HERE, "data", "voice_cache"))

# Who sings in each programme, how often (phrases per hour, roughly) and in what register.
# lead/second: CHIMERA bodies. lo/hi: MIDI range of the lead. words: share of phrases with words
# (the rest is vocalise on open vowels). harmony: chance of a second voice a diatonic third/sixth away.
CAST = {
    "deep-night":  dict(lead="male",   second="male",   lo=45, hi=57, rate=8,  words=0.35, harmony=0.5),
    "before-dawn": dict(lead="female", second="male",   lo=57, hi=69, rate=10, words=0.5,  harmony=0.4),
    "dawn":        dict(lead="child",  second="female", lo=62, hi=74, rate=12, words=0.6,  harmony=0.35),
    "morning":     dict(lead="female", second="child",  lo=60, hi=72, rate=12, words=0.7,  harmony=0.3),
    "noon":        dict(lead="female", second="male",   lo=60, hi=72, rate=10, words=0.7,  harmony=0.45),
    "afternoon":   dict(lead="male",   second="female", lo=50, hi=62, rate=10, words=0.6,  harmony=0.4),
    "dusk":        dict(lead="female", second="female", lo=57, hi=69, rate=14, words=0.5,  harmony=0.7),
    "night":       dict(lead="male",   second="female", lo=48, hi=60, rate=10, words=0.45, harmony=0.5),
}

# Words: small hand-written pools per programme, combined by templates. One line per phrase.
NOUN = {
    "deep-night": ["the tide", "the deep", "the dark", "a stone", "the well", "the hull", "the low road", "the slow stars"],
    "before-dawn": ["the frost", "the glass", "the grey", "a lamp", "the ferry", "the shore", "the cold field", "the last train"],
    "dawn": ["the light", "the birds", "the morning", "a wing", "the hill", "the dew", "the open door", "the first sun"],
    "morning": ["the river", "the bread", "the window", "a bell", "the street", "the clocks", "the bright road", "the new day"],
    "noon": ["the sun", "the salt", "the harbour", "a sail", "the square", "the heat", "the white wall", "the high sky"],
    "afternoon": ["the dust", "the long shade", "the orchard", "a kite", "the garden", "the honey", "the slow hours", "the warm stone"],
    "dusk": ["the lanterns", "the amber", "the evening", "a moth", "the roofs", "the embers", "the red sea", "the far bell"],
    "night": ["the rain", "the static", "the signal", "a moon", "the wires", "the streetlight", "the quiet house", "the long wave"],
}
VERB = ["carry", "hold", "follow", "find", "keep", "wake", "call", "turn", "fold", "drift with", "wait for", "sing to"]
END = ["home", "away", "again", "below", "slowly", "for now", "in time", "all night", "at last", "too"]
TEMPLATES = [
    "{v} {n} {e}",
    "{n} is {a}",
    "{v} me {e}, {n}",
    "{n} and {n2}",
    "and here, {n}",
    "{v} {n}, {v2} {n2}",
    "all of {n} {e}",
]
ADJ = ["calm", "near", "awake", "asleep", "gold", "slow", "still", "open", "low", "kind", "far", "clear"]
VOCALISE = ["ah", "oh", "ooh", "ay", "ee", "oo"]


def line(r, dp):
    pool = NOUN[dp]
    n, n2 = (str(x) for x in r.choice(pool, 2, replace=False))
    v, v2 = (str(x) for x in r.choice(VERB, 2, replace=False))
    t = str(r.choice(TEMPLATES))
    s = t.format(n=n, n2=n2, v=v, v2=v2, e=str(r.choice(END)), a=str(r.choice(ADJ)))
    return s[0].upper() + s[1:] + "."


def phrase_slots(hour):
    """Slot indices of this hour that carry a sung phrase: about CAST.rate per hour, never two in a row,
    and never in the first or last slot (programme crossfades)."""
    mv = movement(hour)
    c = CAST[mv["daypart"]]
    nslots = int(math.ceil(3600 / mv["slot"]))
    p = min(0.45, c["rate"] / nslots)
    r = rng_for("voice-slots", hour)
    out, last = [], -9
    for i in range(1, nslots - 1):
        if r.random() < p and i - last > 1:
            out.append(i)
            last = i
    return out


def _scale_notes(mv, lo, hi):
    sc = SCALES[mv["scale"]]
    return [m for m in range(lo - 2, hi + 3) if (m - mv["root"]) % 12 in sc]


def plan(hour, slot, nsyl_fn):
    """The phrase for (hour, slot): lyrics, lead melody, optional harmony. nsyl_fn(text) -> syllable count."""
    mv = movement(hour)
    dp = mv["daypart"]
    c = CAST[dp]
    r = rng_for("voice", hour, slot)
    words = r.random() < c["words"]
    # 16.12 (#1085): a child lead sings vocalise only. Its worded lines were understood 1 time in 20 (13.12 gate:
    # child 1/20 vs female/male 24-29%), so the word gate in voice_worker.py turned nearly all of them into a
    # vocalise after a wasted render. The draw above is kept so every other phrase keeps its seed.
    if c["lead"] == "child":
        words = False
    if words:
        text = line(r, dp)
        n = nsyl_fn(text)
    else:
        v = str(r.choice(VOCALISE))
        n = int(r.integers(3, 7))
        text = " ".join([v] * n) + "."
    deg, chord = chord_for(mv, slot)
    pcs = {m % 12 for m in chord}
    notes = _scale_notes(mv, c["lo"], c["hi"])
    chordtones = [m for m in notes if m % 12 in pcs and c["lo"] <= m <= c["hi"]]
    idx = notes.index(int(r.choice(chordtones)))
    mel = []
    for k in range(n):
        if k > 0:
            step = int(r.choice([-2, -1, -1, 0, 1, 1, 2, 3] if words else [-1, 0, 1, 2, -2]))
            idx = min(max(idx + step, 0), len(notes) - 1)
            if not (c["lo"] <= notes[idx] <= c["hi"]):
                idx = min(max(idx - 2 * step, 0), len(notes) - 1)
        mel.append(notes[idx])
    # land the last note on the nearest chord tone
    last = mel[-1]
    mel[-1] = min(chordtones, key=lambda m: (abs(m - last), m))
    beat = 60.0 / mv["bpm"]
    budget = mv["slot"] * 1.25 / beat              # beats available (phrase may spill into the next slot)
    if words:
        durs = [float(r.choice([0.5, 1.0, 1.0, 1.5])) for _ in range(n - 1)] + [float(r.choice([2.0, 3.0]))]
    else:
        durs = [float(r.choice([1.5, 2.0, 3.0])) for _ in range(n)]
    scale = min(1.0, budget / sum(durs))
    durs = [round(d * scale * 4) / 4 or 0.25 for d in durs]
    harm = None
    if r.random() < c["harmony"]:
        shift = -2 if r.random() < 0.7 else 2     # a diatonic third below (or above)
        h = []
        for m in mel:
            i = notes.index(m) if m in notes else 0
            h.append(notes[min(max(i + shift, 0), len(notes) - 1)])
        harm = {"body": c["second"], "midi": h}
    return {"hour": hour, "slot": slot, "start_utc": hour * 3600 + slot * mv["slot"], "daypart": dp,
            "bpm": mv["bpm"], "lyrics": text, "words": words, "body": c["lead"], "midi": mel, "beats": durs,
            "harmony": harm, "gain": float(r.uniform(0.75, 1.0)), "pan": float(r.uniform(-0.35, 0.35)),
            "key": mv["key"]}


def cache_path(hour, slot):
    return os.path.join(CACHE, str(hour), "%d.npy" % slot)


def meta_path(hour, slot):
    return os.path.join(CACHE, str(hour), "%d.json" % slot)
