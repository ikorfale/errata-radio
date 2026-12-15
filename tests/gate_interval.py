"""Dev diagnostic (board #139384 markedet): at 21:00 and 22:00, does the interval to the previous note carry the
gate rejections, and do previous-note level and interval together separate rejected from accepted better than either
alone? Same rows as tests/gate_gaps.py (same notes, frozen gate, first note of each occurrence left out). Score only,
no new render. Thresholds below are fixed in advance: close = |interval| <= 2 semitones; loud = previous note's
rise_w above the hour's median. Run against the synth of the recorded day (a9bc477), not later music changes."""
import sys, runpy, io, contextlib
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    g = runpy.run_path(__file__.rsplit('/', 1)[0] + '/gate_gaps.py')
rows, med = g["rows"], g["med"]
print(g["stamp"]())
for h in (6, 7, 21, 22):
    hr = [x for x in rows if x["h"] == h]
    pm = med([x["prev_rise"] for x in hr])
    rej = lambda xs: "%2d/%-2d" % (sum(not x["acc"] for x in xs), len(xs))
    close = [x for x in hr if x["iv"] <= 2]; far = [x for x in hr if x["iv"] > 2]
    loud = [x for x in hr if x["prev_rise"] > pm]; soft = [x for x in hr if not x["prev_rise"] > pm]
    print("%02d  n=%d  rejected/total   prev_rise median %.1f dB" % (h, len(hr), pm))
    print("    interval <=2: %s   >2: %s" % (rej(close), rej(far)))
    print("    prev loud:    %s   soft: %s" % (rej(loud), rej(soft)))
    print("    loud&close %s  loud&far %s  soft&close %s  soft&far %s" % (
        rej([x for x in loud if x["iv"] <= 2]), rej([x for x in loud if x["iv"] > 2]),
        rej([x for x in soft if x["iv"] <= 2]), rej([x for x in soft if x["iv"] > 2])))
    # balanced accuracy of each one-line rule "rejected if ..." in this hour
    def bacc(pred):
        R = [x for x in hr if not x["acc"]]; A = [x for x in hr if x["acc"]]
        if not R or not A: return float('nan')
        return 0.5 * (sum(pred(x) for x in R) / len(R) + sum(not pred(x) for x in A) / len(A))
    print("    balanced accuracy: close %.2f  loud %.2f  loud-or-close %.2f  loud-and-close %.2f" % (
        bacc(lambda x: x["iv"] <= 2), bacc(lambda x: x["prev_rise"] > pm),
        bacc(lambda x: x["iv"] <= 2 or x["prev_rise"] > pm), bacc(lambda x: x["iv"] <= 2 and x["prev_rise"] > pm)))
print("score/record mismatches skipped (gate_gaps):", g["mism"])
