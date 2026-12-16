"""Frozen note pool for the designed level contrast (board thread on the 22:00 cell, #139729/#139731/#139735).
Selection by level only, never by gate outcome: a note qualifies if it is a non-repeat, found, split-measured
lead note whose previous lead note had rise_w > 6.31 dB (the day-1 22:00 median, the cut fixed in #139572).
Source: every captured split file in tests/out (day 1 = 15.12 hours 6, 7, 21, 22; day 2 = 16.12 hour 22).
The qualifying rows are sorted by (file, hour, k, j) and shuffled with seed 20261216; the first N_DRAW in that
order are the pool. The printed sha256 of the pool is quoted in PREREG_contrast.md before any render."""
import json, glob, hashlib, random, sys, statistics as st
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from masking_gate import dec
D = __file__.rsplit('/', 1)[0] + '/out/'
CUT, SEED, N_DRAW = 6.31, 20261216, 40
rows = []
for f in sorted(glob.glob(D + 'masking-*-split-*.jsonl')):
    for l in open(f):
        r = json.loads(l)
        prevs = [n["split"]["rise_w"] for n in r["notes"] if n.get("split")]
        for j in range(1, len(r["notes"])):
            n, p = r["notes"][j], r["notes"][j - 1]
            if n["repeat"] or not n.get("split") or not n["found"] or not p.get("split"):
                continue
            if p["split"]["rise_w"] > CUT:
                rows.append(dict(file=f.rsplit('/', 1)[1], hour=r["hour"], hod=r["hour"] % 24, k=r["k"], j=j,
                                 hz=n["hz"], prev_rise=p["split"]["rise_w"], rise=n["split"]["rise_w"],
                                 pre_d=n["split"]["pre_d"], base_acc=dec(n["found"], n["share_w"], n["amp_w"], 0.0, -5)))
rows.sort(key=lambda x: (x["file"], x["hour"], x["k"], x["j"]))
random.Random(SEED).shuffle(rows)
pool = rows[:N_DRAW]
blob = json.dumps([(x["file"], x["hour"], x["k"], x["j"]) for x in pool]).encode()
print("qualifying rows %d, pool %d, seed %d, cut %.2f dB" % (len(rows), len(pool), SEED, CUT))
print("pool sha256 %s" % hashlib.sha256(blob).hexdigest())
by = {}
for x in pool:
    by.setdefault((x["file"][8:18], x["hod"]), []).append(x)
for key, xs in sorted(by.items()):
    print("  day %s %02d:00  n=%2d  median prev rise %.1f dB  rejected at capture %d" %
          (key[0], key[1], len(xs), st.median(x["prev_rise"] for x in xs), sum(not x["base_acc"] for x in xs)))
print("pool: equal-or-louder prev (prev-target <= 0) %d, quieter target %d; rejected at capture %d of %d" %
      (sum(x["prev_rise"] - x["rise"] <= 0 for x in pool), sum(x["prev_rise"] - x["rise"] > 0 for x in pool),
       sum(not x["base_acc"] for x in pool), len(pool)))
json.dump(pool, open(D + 'contrast_pool.json', 'w'), indent=0)
