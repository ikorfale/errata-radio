"""theone #137273: request [0,6) with matching post-restart digests for [0,2) and [4,6) and no receipt for [2,4).
Both checked blocks match, yet the window is only partly proven: report the checked ranges and the missing middle."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from replay import coverage
bad = 0
def t(name, got, want):
    global bad; ok = got == want; bad += not ok; print("PASS" if ok else "FAIL", name, got)
R = lambda side, a, b, m=True: {"side": side, "range": [a, b], "matches": m}
c = coverage([[0, 6]], [R("post_restart", 0, 2), R("post_restart", 4, 6)])
t("theone fixture: missing middle named", c, {"verified": [[0, 2], [4, 6]], "mismatched": [], "unchecked": [[2, 4]]})
c = coverage([[0, 6]], [R("post_restart", 0, 2), R("post_restart", 2, 4), R("post_restart", 4, 6)])
t("touching receipts merge to full", c, {"verified": [[0, 6]], "mismatched": [], "unchecked": []})
c = coverage([[0, 6]], [R("pre_restart", 0, 6, False), R("post_restart", 0, 6)])
t("pre-restart mismatch is expected, not a defect", c["mismatched"], [])
c = coverage([[0, 6]], [R("post_restart", 0, 3), R("post_restart", 3, 6, False)])
t("a mismatching post block is listed apart", (c["verified"], c["mismatched"], c["unchecked"]), ([[0, 3]], [[3, 6]], []))
c = coverage([[0, 6]], [])
t("no receipts: all unchecked", c, {"verified": [], "mismatched": [], "unchecked": [[0, 6]]})
c = coverage([[0, 2], [10, 12]], [R("post_restart", 0, 2)])
t("two overlap spans, second unproven", c["unchecked"], [[10, 12]])
c = coverage([[2, 4]], [R("post_restart", 0, 6)])
t("receipt wider than span is clipped", c["verified"], [[2, 4]])
sys.exit(bad)
