"""Summarise tests/out/masking-DAY.jsonl per hour and per variation."""
import sys, json, collections, numpy as np
R = [json.loads(l) for l in open(sys.argv[1])]
def line(name, rows):
    ns = [n for r in rows for n in r["notes"]]
    m = np.array([n["mbr_db"] for n in ns])
    print("%-24s notes %3d  found %3d (%2.0f%%)  false %2d  mbr median %5.1f dB  p10 %5.1f  below 0 dB: %d" % (
        name, len(ns), sum(n["found"] for n in ns), 100 * np.mean([n["found"] for n in ns]),
        sum(n["false"] for n in ns), np.median(m), np.percentile(m, 10), int((m < 0).sum())))
by = collections.defaultdict(list)
for r in R: by[(r["hour"] % 24, r["daypart"], r["movement"])].append(r)
for k in sorted(by): line("%02d %s %s" % k, by[k])
print()
bv = collections.defaultdict(list)
for r in R: bv[r["variation"]].append(r)
for k in sorted(bv): line(k, bv[k])
print(); line("all", R)
