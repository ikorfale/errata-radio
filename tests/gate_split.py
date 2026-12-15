"""Dev diagnostic (board #139316 markedet, #139318 theone), current gains, frozen gate, not a reread of the holdout:
for notes found ungated but rejected by the gate (amp_db < -5), split amp_db = rise - pre into its two terms:
  rise_w  in-band positive rise after onset (broadcast)      pre_w  register level in the 0.15 s before onset
and pre_w into its sources from the same clock: pre_m = bed alone (muted render), pre_d = motif alone (broadcast -
muted: the previous notes' tails). pre_sum = pre_m + pre_d in power; pre_w - pre_sum shows the cross-term, so no
dB is subtracted to assign a cause. Compared against the gate-accepted notes of the same hour (medians).
A note-alone render without the preceding tail (theone's 'target alone') is not done here.
Sanity: amp_w of each eligible note vs the holdout-2 file of 15.12 (rendered before the repeat phase fix f49abfc)."""
import json, sys, statistics as st
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from masking_gate import dec
D = __file__.rsplit('/', 1)[0] + '/out/'


def load(path):
    d = {}
    for line in open(path):
        r = json.loads(line)
        h = r["hour"] % 24
        for i, n in enumerate(r["notes"]):
            d[(h, r["k"], i)] = n
    return d


new = {}
for hs in ("6-7", "21-22"):
    new.update(load(D + "masking-1797292800-split-%s.jsonl" % hs))
med = lambda xs: st.median(xs) if xs else float('nan')
print("hour group     n  amp   rise_w  pre_w  pre_m  pre_d  pre_sum | pre_d>pre_m  (dB, medians; rejected = found ungated, amp<-5)")
for h in (6, 7, 21, 22):
    old = load(D + "masking-1797292800-h2-cur-%02d.jsonl" % h)
    el = [k for k in new if k[0] == h and not new[k]["repeat"] and new[k]["split"]]
    same = sum(abs(new[k]["amp_w"] - old[k]["amp_w"]) < 0.01 for k in el if k in old)
    for name, keep in (("rejected", False), ("accepted", True)):
        g = [new[k] for k in el if new[k]["found"] and dec(new[k]["found"], new[k]["share_w"], new[k]["amp_w"], 0.0, -5) == keep]
        sp = [n["split"] for n in g]
        col = lambda key: med([s[key] for s in sp])
        tail_dom = sum(s["pre_d"] > s["pre_m"] for s in sp)
        print("%02d   %-8s %3d %5.1f %7.1f %6.1f %6.1f %6.1f %7.1f | %d of %d" % (
            h, name, len(g), med([n["amp_w"] for n in g]), col("rise_w"), col("pre_w"), col("pre_m"), col("pre_d"),
            col("pre_sum"), tail_dom, len(sp)))
    print("     sanity: amp_w identical to holdout-2 file for %d of %d eligible notes" % (same, len(el)))
