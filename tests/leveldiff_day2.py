"""Second captured day for the 22:00 level-difference cell (board #139572, rules fixed before this render).
Day 1 = 15.12 (masking-1797292800-split-21-22.jsonl), day 2 = 16.12 22:00 (masking-1797379200-split-22.jsonl),
both rendered against the synth of the recorded day (run in a worktree of a9bc477, like gate_leveldiff.py).
Rules from #139572, applied with DAY-1 cut points as numbers:
  loud = previous note's rise_w above the day-1 22:00 median (6.3 dB; the post's wording "above 3 dB of the day-1
         median" was a slip for this, noted in the journal before the render; the literal >median+3 dB reading is
         printed below as a sensitivity row, it does not decide);
  equal-or-louder = prev rise_w - target rise_w <= 0 dB.
Deciding cell: loud & equal-or-louder. Masking reading goes if, pooled, the cell has >= 8 notes and >= half rejected,
or if day 2 alone shows a higher rejection share there than in loud & quieter. Pooled < 8 notes: "still undecided"."""
import json, sys, statistics as st
sys.path.insert(0, __file__.rsplit('/', 1)[0])
sys.path.insert(0, __file__.rsplit('/', 2)[0])
from masking_gate import dec
import synth, voice
from synthstamp import stamp
from masking import movement
D = __file__.rsplit('/', 1)[0] + '/out/'


def rows_of(fname, hour_of_day=22):
    rows, mism = [], 0
    for l in open(D + fname):
        r = json.loads(l)
        hour = r["hour"]
        if hour % 24 != hour_of_day:
            continue
        mv = movement(hour)
        ms = synth.motif_slots(mv, set(voice.phrase_slots(hour)))
        var, notes = synth.motif_notes(mv, synth.chord_for(mv, ms[r["k"]])[0], r["k"])
        if len(notes) != len(r["notes"]):
            mism += 1; continue
        for j in range(1, len(notes)):
            n, p = r["notes"][j], r["notes"][j - 1]
            if abs(synth.midi_hz(notes[j][0]) - n["hz"]) > 0.6:
                mism += 1; continue
            if n["repeat"] or not n["split"] or not n["found"] or not p["split"]:
                continue
            rows.append(dict(acc=dec(n["found"], n["share_w"], n["amp_w"], 0.0, -5),
                             prev=p["split"]["rise_w"], diff=p["split"]["rise_w"] - n["split"]["rise_w"]))
    return rows, mism


print(stamp())
d1, m1 = rows_of("masking-1797292800-split-21-22.jsonl")
d2, m2 = rows_of("masking-1797379200-split-22.jsonl")
cut = st.median([x["prev"] for x in d1])
print("day1 22:00 n=%d (mismatch %d)  day2 22:00 n=%d (mismatch %d)  day-1 prev_rise median %.2f dB" % (len(d1), m1, len(d2), m2, cut))
rej = lambda xs: (sum(not x["acc"] for x in xs), len(xs))
fmt = lambda c: "%d/%d" % c if c[1] else "-"
for label, c in (("intended: loud = prev > day-1 median", cut), ("sensitivity only: prev > median + 3 dB", cut + 3)):
    print(label, "(%.2f dB)" % c)
    res = {}
    for name, rs in (("day1", d1), ("day2", d2), ("pooled", d1 + d2)):
        loud = [x for x in rs if x["prev"] > c]
        eq, qu = rej([x for x in loud if x["diff"] <= 0]), rej([x for x in loud if x["diff"] > 0])
        res[name] = (eq, qu, len(loud))
        print("  %-6s loud-prev rows %2d   equal-or-louder %-6s  quieter %-6s" % (name, len(loud), fmt(eq), fmt(qu)))
    eq, qu, _ = res["pooled"]; e2, q2, n2 = res["day2"]
    share = lambda c: c[0] / c[1] if c[1] else float('nan')
    if eq[1] >= 8 and eq[0] >= eq[1] / 2:
        v = "masking reading GOES (pooled deciding cell %d/%d, >= 8 notes, >= half rejected)" % eq
    elif e2[1] and q2[1] and share(e2) > share(q2):
        v = "masking reading GOES (day 2 alone flips the order: %s vs %s)" % (fmt(e2), fmt(q2))
    elif eq[1] < 8:
        v = "still undecided (pooled deciding cell has %d notes < 8)" % eq[1]
    else:
        v = "masking reading STANDS (pooled deciding cell %d/%d, under half rejected; day 2 does not flip)" % eq
    if n2 < 4:
        v += "; day 2 has only %d loud-previous rows (< 4, flagged in advance)" % n2
    print("  verdict:", v)
