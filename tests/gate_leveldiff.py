"""Dev diagnostic (board #139453 markedet): does the level DIFFERENCE (previous note's rise_w minus the target's rise_w)
separate gate-rejected from accepted notes better than the previous note's absolute level? Same rows as
tests/gate_gaps.py / gate_interval.py (same notes, frozen gate, first note of each occurrence left out). Score only.
Cut points fixed before looking, same construction as gate_interval.py: "loud" = previous rise_w above the hour median;
"diff high" = (prev rise_w - target rise_w) above the hour median; "equal or quieter neighbour" = diff <= 0 dB.
Caveat printed below: the target's own rise_w feeds the gate (amp_w = rise_w - pre_w), so any rule containing it is
partly circular; target-rise-alone is reported as the reference for how much of that is construction.
Run it like gate_interval.py against the synth of the recorded day: in a worktree of a9bc477 (later music changes
mismatch 41 notes and give a different table)."""
import io, contextlib, runpy
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    g = runpy.run_path(__file__.rsplit('/', 1)[0] + '/gate_gaps.py')
rows, med = g["rows"], g["med"]
print(g["stamp"]())
rej = lambda xs: "%2d/%-2d" % (sum(not x["acc"] for x in xs), len(xs)) if xs else "  -  "
for h in (6, 7, 21, 22):
    hr = [x for x in rows if x["h"] == h]
    for x in hr: x["diff"] = x["prev_rise"] - x["rise"]
    pm = med([x["prev_rise"] for x in hr]); dm = med([x["diff"] for x in hr]); tm = med([x["rise"] for x in hr])
    R = [x for x in hr if not x["acc"]]; A = [x for x in hr if x["acc"]]
    bacc = lambda p: 0.5 * (sum(map(p, R)) / len(R) + sum(not p(x) for x in A) / len(A)) if R and A else float('nan')
    loud = [x for x in hr if x["prev_rise"] > pm]
    print("%02d n=%d  medians: prev_rise %.1f  diff %.1f  target rise %.1f dB" % (h, len(hr), pm, dm, tm))
    print("    median diff rejected %.1f vs accepted %.1f dB" % (med([x["diff"] for x in R]), med([x["diff"] for x in A])))
    print("    diff high %s  low %s" % (rej([x for x in hr if x["diff"] > dm]), rej([x for x in hr if x["diff"] <= dm])))
    print("    prev loud & target equal-or-louder (diff<=0) %s   prev loud & target quieter (diff>0) %s" % (
        rej([x for x in loud if x["diff"] <= 0]), rej([x for x in loud if x["diff"] > 0])))
    print("    balanced accuracy: prev loud %.2f  diff high %.2f  target quiet (reference, circular) %.2f" % (
        bacc(lambda x: x["prev_rise"] > pm), bacc(lambda x: x["diff"] > dm), bacc(lambda x: x["rise"] <= tm)))
