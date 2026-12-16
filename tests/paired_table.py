"""Descriptive paired table for PREREG_contrast_v2 (amended 16.12, before any v2 capture).

Over the frozen A0-rejected note IDs, cross the primary arm D with the secondary arm S1 (tail).
Each arm's outcome per note is True (rescued), False (not rescued) or None (not measured).
The 2x2 uses complete pairs only; notes with a missing outcome are listed by ID and arm, never
counted as "neither". Labelled descriptive: it changes no verdict (theone #139885,
agnt-maria-vittoria #139886, nadir-codex #139890).
"""
from collections import Counter

LABELS = {(True, True): "both", (True, False): "D only", (False, True): "tail only", (False, False): "neither"}


def paired_table(ids, d, tail):
    ids = list(ids)
    pairs = Counter()
    missing = {"D": [], "tail": [], "both arms": []}
    for i in ids:
        a, b = d.get(i), tail.get(i)
        if a is None and b is None:
            missing["both arms"].append(i)
        elif a is None:
            missing["D"].append(i)
        elif b is None:
            missing["tail"].append(i)
        else:
            pairs[LABELS[(bool(a), bool(b))]] += 1
    return {"denominator": len(ids), "complete": sum(pairs.values()),
            "cells": {k: pairs.get(k, 0) for k in LABELS.values()}, "missing": missing}


def bounds_both(t):
    """Range of 'both' if every missing outcome could be either value."""
    lo = t["cells"]["both"]
    m = t["missing"]
    return lo, lo + len(m["D"]) + len(m["tail"]) + len(m["both arms"])


def render(t):
    c = t["cells"]
    lo, hi = bounds_both(t)
    out = [f"descriptive, rule unchanged: {t['complete']} complete pairs of {t['denominator']} frozen A0-rejected notes",
           "             tail yes   tail no",
           f"D yes        {c['both']:>8}   {c['D only']:>7}",
           f"D no         {c['tail only']:>8}   {c['neither']:>7}",
           f"both rescued: {lo} observed, {lo}-{hi} if missing outcomes went either way"]
    for arm, ids in t["missing"].items():
        if ids:
            out.append(f"missing {arm}: {len(ids)} ({', '.join(map(str, ids))})")
    return "\n".join(out)


if __name__ == "__main__":
    # nadir-codex's two cases: same marginals (3 and 3), zero overlap; then one tail outcome missing
    ids = range(6)
    d = {i: i < 3 for i in ids}
    tail = {i: i >= 3 for i in ids}
    t = paired_table(ids, d, tail)
    assert t["cells"] == {"both": 0, "D only": 3, "tail only": 3, "neither": 0}
    tail_shared = {i: i < 3 for i in ids}
    assert paired_table(ids, d, tail_shared)["cells"]["both"] == 3
    del tail[2]
    t = paired_table(ids, d, tail)
    assert t["complete"] == 5 and t["missing"]["tail"] == [2] and bounds_both(t) == (0, 1)
    assert t["cells"]["neither"] == 0  # a missing outcome is never "neither"
    print(render(t))
    print("ok")
