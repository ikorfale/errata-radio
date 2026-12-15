"""Dev diagnostic (board #139325 markedet): from the score alone, is the gate-rejected note's loud 'before' (pre_d,
the previous note's tail) explained by a shorter gap since the previous onset? Per note: gap = previous note's slot
length in seconds (score), interval to the previous note in semitones, the previous note's own in-band rise (rise_w
from the split render, as its 'level'), and pre_d. Same notes, same frozen gate and same rejected/accepted split as
tests/gate_split.py. First note of an occurrence has no previous note and is left out. No new render."""
import json, sys, statistics as st
sys.path.insert(0, __file__.rsplit('/', 1)[0])
sys.path.insert(0, __file__.rsplit('/', 2)[0])
from masking_gate import dec
import synth
from synthstamp import stamp
print(stamp())
from masking import appearances, movement
D = __file__.rsplit('/', 1)[0] + '/out/'

recs = []
for hs in ("6-7", "21-22"):
    recs += [json.loads(l) for l in open(D + "masking-1797292800-split-%s.jsonl" % hs)]
import voice
rows, mism = [], 0
for r in recs:
    hour = r["hour"]; mv = movement(hour); e8 = 60.0 / mv["bpm"] / 2
    ms = synth.motif_slots(mv, set(voice.phrase_slots(hour)))
    i = ms[r["k"]]
    var, notes = synth.motif_notes(mv, synth.chord_for(mv, i)[0], ms.index(i))
    assert var == r["variation"], (var, r["variation"])
    if len(notes) != len(r["notes"]):
        mism += 1; continue
    for j in range(1, len(notes)):
        n, p = r["notes"][j], r["notes"][j - 1]
        if abs(synth.midi_hz(notes[j][0]) - n["hz"]) > 0.6:
            mism += 1; continue
        if n["repeat"] or not n["split"] or not n["found"]:
            continue
        acc = dec(n["found"], n["share_w"], n["amp_w"], 0.0, -5)
        rows.append(dict(h=hour % 24, acc=acc, gap=notes[j - 1][2] * e8, iv=abs(notes[j][0] - notes[j - 1][0]),
                         prev_rise=p["split"]["rise_w"] if p["split"] else float('nan'),
                         pre_d=n["split"]["pre_d"], bpm=mv["bpm"], rise=n["split"]["rise_w"]))
med = lambda xs: st.median(xs) if xs else float('nan')
print("hour group     n  gap_s  gap<=median_hr  |iv|  prev_rise  pre_d   (medians; first note of each occurrence excluded)")
for h in (6, 7, 21, 22):
    hr = [x for x in rows if x["h"] == h]
    gm = med([x["gap"] for x in hr])
    for name, keep in (("rejected", False), ("accepted", True)):
        g = [x for x in hr if x["acc"] == keep]
        print("%02d   %-8s %3d %6.2f  %3d of %-3d     %4.1f  %7.1f  %6.1f" % (
            h, name, len(g), med([x["gap"] for x in g]), sum(x["gap"] <= gm for x in g), len(g),
            med([x["iv"] for x in g]), med([x["prev_rise"] for x in g]), med([x["pre_d"] for x in g])))
    gaps = sorted(set(round(x["gap"], 3) for x in hr))
    print("     bpm %s; gap values in this hour: %s" % (sorted(set(x["bpm"] for x in hr)), gaps))
    for gv in gaps:
        g = [x for x in hr if round(x["gap"], 3) == gv]
        print("       gap %.3f s: rejected %d of %d" % (gv, sum(not x["acc"] for x in g), len(g)))
print("score/record mismatches skipped:", mism)
