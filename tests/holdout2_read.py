"""#1083 readout of holdout day 2 (GATE_PREREG.md, amendments 13.12): per hour, old vs current gains on matched mixes.
Columns: eligible, solo ceiling, ungated found, gated found, false (gated, muted); mix loss = solo - ungated.
Paired: missed->found / found->missed on gated decisions over the same eligible notes. No pooled row."""
import json, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from masking_gate import dec
TS, TA = 0.0, -5
O = __file__.rsplit('/', 1)[0] + '/out/masking-1797292800-h2-%s-%02d.jsonl'

def load(g, h):
    d = {}
    for line in open(O % (g, h)):
        r = json.loads(line)
        for i, n in enumerate(r["notes"]):
            d[(r["k"], i)] = n
    return d

print("hour gains elig solo ungated gated false mixloss | paired gated: miss->found found->miss  (same notes: pitch match)")
for h in (2, 6, 7, 21, 22):
    c, o = load('cur', h), load('old', h)
    keys = sorted(set(c) & set(o))
    pm = sum(c[k]["hz"] == o[k]["hz"] for k in keys)
    el = [k for k in keys if not c[k]["repeat"]]
    row = {}
    for g, d in (('old', o), ('cur', c)):
        solo = sum(bool(d[k]["solo_found"]) for k in el)
        ung = sum(bool(d[k]["found"]) for k in el)
        gat = [dec(d[k]["found"], d[k]["share_w"], d[k]["amp_w"], TS, TA) for k in el]
        fal = sum(dec(d[k]["false"], d[k]["share_m"], d[k]["amp_m"], TS, TA) for k in el)
        row[g] = gat
        print("%02d   %-4s  %3d  %3d   %3d    %3d   %3d   %3d" % (h, g, len(el), solo, ung, sum(gat), fal, solo - ung))
    mf = sum((not a) and b for a, b in zip(row['old'], row['cur']))
    fm = sum(a and (not b) for a, b in zip(row['old'], row['cur']))
    um = sum((not o[k]["found"]) and bool(c[k]["found"]) for k in el); uf = sum(bool(o[k]["found"]) and not c[k]["found"] for k in el)
    ufa = [sum(bool(d[k]["false"]) for k in el) for d in (o, c)]
    print("     ungated paired: missed->found %d, found->missed %d; ungated false old %d cur %d" % (um, uf, ufa[0], ufa[1]))
    print("     paired: missed->found %d, found->missed %d; notes in both %d/%d/%d, pitch match %d" % (mf, fm, len(keys), len(c), len(o), pm))
