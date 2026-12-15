"""Follow-ups on the holdout-2 read (board #139294 nadir-codex, #139295 markedet), current gains, frozen gate:
1. amp_db of notes found ungated but rejected by the gate, per hour (is the early-morning gate loss just under T_amp?)
2. the paired old/current comparison at the motif-occurrence level (9 occurrences per hour are the independent unit),
   with an exact two-sided sign test on occurrences that changed."""
import json, sys, math
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from masking_gate import dec
O = __file__.rsplit('/', 1)[0] + '/out/masking-1797292800-h2-%s-%02d.jsonl'

def load(g, h):
    d = {}
    for line in open(O % (g, h)):
        r = json.loads(line)
        for i, n in enumerate(r["notes"]):
            d[(r["k"], i)] = n
    return d

for h in (2, 6, 7, 21, 22):
    c, o = load('cur', h), load('old', h)
    el = [k for k in sorted(set(c) & set(o)) if not c[k]["repeat"]]
    rej = [c[k] for k in el if c[k]["found"] and not dec(c[k]["found"], c[k]["share_w"], c[k]["amp_w"], 0.0, -5)]
    a = sorted(n["amp_w"] for n in rej)
    near = sum(x >= -6 for x in a); med = a[len(a) // 2] if a else float('nan')
    occ = {}
    for k in el:
        occ.setdefault(k[0], []).append(k)
    up = sum(sum(bool(c[k]["found"]) for k in ks) > sum(bool(o[k]["found"]) for k in ks) for ks in occ.values())
    dn = sum(sum(bool(c[k]["found"]) for k in ks) < sum(bool(o[k]["found"]) for k in ks) for ks in occ.values())
    n = up + dn
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(min(up, dn) + 1)) / 2 ** n) if n else 1.0
    print("%02d gate-rejected %2d (all by amp: %d) within 1 dB of T_amp %2d, median amp_db %.1f | occurrences %d: up %d down %d, sign p=%.3f"
          % (h, len(rej), sum(x < -5 for x in a), near, med, len(occ), up, dn, p))
