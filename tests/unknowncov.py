"""Unknown predecessor boundary (nadir-codex #137208): a cold start at B whose previous process left no trusted
last sample. [B,B+n) is eligible; [B-1,B+n) is refused UNKNOWN_COVERAGE (exit 6), distinct from a measured gap
(exit 5). The unknown region runs back to the previous known cold start, not further."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from replay import cold_starts, check_gaps, WindowError, HOUR
from synth import SR

h = 499160; P0 = h * HOUR + 50 * SR; B = h * HOUR + 1000 * SR + 3; G = B - 20 * SR; C = h * HOUR + 2000 * SR
arch = {h: {"cold_starts": [{"sample": P0, "why": "process start", "predecessor_boundary": "measured", "gap_from_sample": P0 - SR},
                            {"sample": B, "why": "process start", "predecessor_boundary": "unknown", "unknown_reason": "no last-sample file"},
                            {"sample": C, "why": "process start", "predecessor_boundary": "measured", "gap_from_sample": C - 5 * SR}]}}
ov = {h: {"cold_starts": [{"sample": B, "why": "process start", "predecessor_boundary": "overlap", "overlap_to_sample": B + 4 * SR}]}}
legacy = {h: {"cold_starts": [{"sample": B, "why": "process start"}]}}   # archived before the field existed
def run(a, b, ar=arch):
    try:
        check_gaps(a, b, cold_starts(a, b, archive=lambda hh, src: ar.get(hh))); return "ok"
    except WindowError as e:
        return e.code
cases = [("[B,B+n)", (B, B + 10 * SR), "ok"),
         ("[B-1,B+n)", (B - 1, B + 10 * SR), 6),
         ("[B-1,B) wholly in the unknown prefix", (B - 1, B), 6),
         ("[P0+1,P0+2) just after the earlier known start", (P0 + 1, P0 + 2), 6),
         ("before the earlier start and its measured gap", (P0 - 3 * SR, P0 - 2 * SR), "ok"),
         ("[P0-1,P0) inside its measured gap", (P0 - 1, P0), 5),
         ("measured gap [C-5s,C) still exit 5", (C - 2 * SR, C + SR), 5),
         ("overlap: [B-1,B+1) is not refused", (B - 1, B + 1), "ok"),
         ("legacy entry, no fields: fail closed", (B - 1, B + 1), 6)]
bad = 0
for name, (a, b), want in cases:
    got = run(a, b, legacy if name.startswith("legacy") else ov if name.startswith("overlap") else arch); ok = got == want; bad += not ok
    print(("PASS" if ok else "FAIL"), name, got)
sys.exit(bad)
