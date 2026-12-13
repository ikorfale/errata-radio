"""Frozen gate for the motif detector (board thread on Longwave masking, #138562-#138580).

found = pitch-class hit of the strongest onset rise (+-50 cents, as before) AND share >= T_share AND amp_db >= T_amp.
The same rule scores the broadcast render (found) and the motif-muted render (false find).

Preregistered (written before any holdout render):
  dev hours: 13.12 01:00 and 04:00 UTC, first 9 appearances each (already published, so development only)
  eligible notes: not a repeat of the previous pitch (repeats reported in their own row, never as masking misses)
  false-find ceiling on muted dev renders: 5% of eligible notes
  minimum useful find rate on broadcast dev renders: 50% of eligible notes
  choice: the (T_share, T_amp) pair on the grid with the highest dev find rate under the ceiling;
          ties -> lower false-find rate, then lower T_amp, then lower T_share.
  If no pair meets both conditions: "gate not found", no holdout numbers are claimed.
usage: masking_gate.py choose DEV.jsonl  |  masking_gate.py apply HOLDOUT.jsonl T_share T_amp
"""
import json, sys
from collections import defaultdict

SHARES = [round(0.05 * i, 2) for i in range(0, 20)]
AMPS = list(range(-30, 21))
FF_CEIL, MIN_FIND = 0.05, 0.50


def notes(path, hours=None):
    for line in open(path):
        r = json.loads(line)
        if hours is None or r["hour"] % 24 in hours:
            for i, n in enumerate(r["notes"]):
                yield r["hour"], r["k"], i, n


def dec(hit, share, amp, ts, ta):
    return bool(hit) and share is not None and share >= ts and amp >= ta


def choose(path):
    ns = [n for _, _, _, n in notes(path, {1, 4}) if not n["repeat"] and n["share_w"] is not None]
    best = None
    for ts in SHARES:
        for ta in AMPS:
            tp = sum(dec(n["found"], n["share_w"], n["amp_w"], ts, ta) for n in ns)
            fp = sum(dec(n["false"], n["share_m"], n["amp_m"], ts, ta) for n in ns)
            fr, ff = tp / len(ns), fp / len(ns)
            if ff <= FF_CEIL:
                key = (fr, -ff, -ta, -ts)
                if best is None or key > best[0]:
                    best = (key, ts, ta, tp, fp)
    n = len(ns)
    base_tp = sum(bool(x["found"]) for x in ns); base_fp = sum(bool(x["false"]) for x in ns)
    print("dev eligible notes %d; ungated: found %d, false %d" % (n, base_tp, base_fp))
    if best is None or best[3] / n < MIN_FIND:
        print("GATE NOT FOUND" + ("" if best is None else " (best under ceiling: T_share %.2f T_amp %d found %d/%d false %d/%d)" % (best[1], best[2], best[3], n, best[4], n)))
        return
    print("GATE T_share %.2f T_amp %d dB: found %d/%d, false %d/%d" % (best[1], best[2], best[3], n, best[4], n))


def apply(path, ts, ta):
    by = defaultdict(list)
    for h, k, i, n in notes(path):
        by[h].append(n)
    for h in sorted(by):
        ns = by[h]
        el = [n for n in ns if not n["repeat"]]; rp = [n for n in ns if n["repeat"]]
        tp = sum(dec(n["found"], n["share_w"], n["amp_w"], ts, ta) for n in el)
        fp = sum(dec(n["false"], n["share_m"], n["amp_m"], ts, ta) for n in el)
        solo = sum(dec(n["solo_found"], n["share_w"], n["amp_w"], -1, -999) for n in el)
        rtp = sum(dec(n["found"], n["share_w"], n["amp_w"], ts, ta) for n in rp)
        print("%02d:00 eligible %d: broadcast found %d (FN %d), muted false %d (TN %d); solo ceiling %d; repeats %d, found %d"
              % (h % 24, len(el), tp, len(el) - tp, fp, len(el) - fp, solo, len(rp), rtp))


if __name__ == "__main__":
    if sys.argv[1] == "choose":
        choose(sys.argv[2])
    else:
        apply(sys.argv[2], float(sys.argv[3]), float(sys.argv[4]))
