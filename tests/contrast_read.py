"""Readout of the designed level contrast by tests/PREREG_contrast.md, from tests/out/contrast_rows.jsonl.
Checks first (identity, target unchanged by the release knob, no harm); if one fails, it says so and reads nothing.
Construction note printed with the result: the release fade starts at the target's onset, so the gate's 'before'
window (150 ms to 10 ms before the onset, the denominator of amp_db) is the same in both release arms; this design
can only detect the previous note's overlap after the onset (seen in the one-note smoke test before the full run)."""
import json, os, sys, collections, statistics as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from masking_gate import dec
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
acc = lambda n: dec(n["found"], n["share_w"], n["amp_w"], 0.0, -5)
by = collections.defaultdict(dict)
for l in open(os.path.join(D, "contrast_rows.jsonl")):
    r = json.loads(l)
    by[(r["file"], r["hour"], r["k"], r["j"])][(r["release"], r["gain"])] = r
notes = [v for v in by.values() if len(v) == 4 and all(a["row"] for a in v.values())]
print("notes with all four arms: %d of %d keys" % (len(notes), len(by)))

# check 1: identity with the capture
drop = [v for v in notes if acc(v[("orig", "orig")]["row"]) != v[("orig", "orig")]["cap"]["base_acc"]]
print("check 1 identity: orig/orig verdict differs from capture in %d notes (stop if > 3)" % len(drop))
for v in drop:
    o = v[("orig", "orig")]; print("   ", o["hour"] % 24, o["k"], o["j"], "capture acc", o["cap"]["base_acc"], "now amp_w", o["row"]["amp_w"])
dr = [abs(v[("orig", "orig")]["row"]["split"]["rise_w"] - v[("orig", "orig")]["cap"]["rise"]) for v in notes]
print("    |rise_w now - captured|: median %.3f, max %.3f dB" % (st.median(dr), max(dr)))
# check 2: the target's own signal is bit-identical across release arms
bad2 = [v for v in notes for g in ("orig", "raised") if v[("orig", g)]["tgt_sha"] != v[("short", g)]["tgt_sha"]]
print("check 2 target unchanged by release knob: %d sha mismatches; fade applied in %d of %d short arms (prev rang at onset %d)" % (
    len(bad2), sum(v[("short", g)]["hit_prev"] > 0 for v in notes for g in ("orig", "raised")), 2 * len(notes),
    sum(bool(v[("short", g)]["prev_rang"]) for v in notes for g in ("orig", "raised"))))
keep = [v for v in notes if v not in drop]
# check 3: no harm
harm = [v for v in keep if acc(v[("orig", "orig")]["row"]) and not acc(v[("short", "orig")]["row"])]
print("check 3 no harm: short/orig rejects %d notes that orig/orig accepted" % len(harm))
if len(drop) > 3 or bad2 or harm:
    print("A CHECK FAILED: no reading."); sys.exit(0)

R = [v for v in keep if not acc(v[("orig", "orig")]["row"])]
flips = [v for v in R if acc(v[("short", "orig")]["row"])]
print("\nPRIMARY  rejected in orig/orig: %d; pass with the short tail at unchanged gain: %d" % (len(R), len(flips)))
if len(R) < 8:
    verdict = "underpowered, no verdict"
elif len(flips) >= len(R) / 2 and len(flips) >= 6:
    verdict = "masking by the previous tail"
elif len(flips) <= len(R) / 4:
    verdict = "not masking by the tail (after the onset; the 'before' window is untouched by construction)"
else:
    verdict = "undecided"
print("VERDICT (prereg rule): " + verdict)

print("\nSECONDARY (labelled, decides nothing)")
gs = [v for v in R if acc(v[("orig", "raised")]["row"])]
print("  gain sensitivity: of %d rejected, %d pass with the target raised (orig tail)" % (len(R), len(gs)))
rs = [v for v in R if not acc(v[("orig", "raised")]["row"])]
print("  still rejected when raised: %d; of those, pass with short tail too: %d" % (len(rs), sum(acc(v[("short", "raised")]["row"]) for v in rs)))
d_amp = [v[("short", "orig")]["row"]["amp_w"] - v[("orig", "orig")]["row"]["amp_w"] for v in keep]
d_amp_g = [v[("orig", "raised")]["row"]["amp_w"] - v[("orig", "orig")]["row"]["amp_w"] for v in keep]
print("  amp_w change, short tail: median %+.2f dB (min %+.2f, max %+.2f); raised gain: median %+.2f dB (median raise %.1f dB)" % (
    st.median(d_amp), min(d_amp), max(d_amp), st.median(d_amp_g), st.median(v[("orig", "raised")]["g_db"] for v in keep)))

print("\nPER NOTE (capture day/hour, that day-hour median prev rise beside each)")
grp = collections.defaultdict(list)
for v in keep:
    o = v[("orig", "orig")]; grp[(o["file"][8:18], o["hour"] % 24)].append(o["cap"]["prev_rise"])
day = {"1797292800": "15.12", "1797379200": "16.12"}
print("  day   hh  k j  med_prev prev_rise  rise  g_db  pre_d  oo so or sr   amp_w oo/so/or/sr")
for v in sorted(keep, key=lambda v: (v[("orig", "orig")]["file"], v[("orig", "orig")]["hour"], v[("orig", "orig")]["k"], v[("orig", "orig")]["j"])):
    o = v[("orig", "orig")]; key = (o["file"][8:18], o["hour"] % 24)
    a = [v[x]["row"] for x in (("orig", "orig"), ("short", "orig"), ("orig", "raised"), ("short", "raised"))]
    print("  %s %02d %2d %d  %6.1f  %8.2f %6.2f %5.1f %6.1f   %s   %s" % (
        day.get(key[0], key[0]), key[1], o["k"], o["j"], st.median(grp[key]), o["cap"]["prev_rise"], o["cap"]["rise"],
        v[("orig", "raised")]["g_db"], o["row"]["split"]["pre_d"], " ".join("A " if acc(x) else "r " for x in a),
        "/".join("%.1f" % x["amp_w"] for x in a)))
