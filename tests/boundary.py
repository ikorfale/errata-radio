"""Half-open restart boundary (nadir-codex #137263): the old process's encoder input ends at P (exclusive), the new
one starts at N. N=P-1 -> overlap [N,P) of one sample; N=P -> contiguous, gap 0; N=P+1 -> measured gap [P,N) of one
sample; no P -> unknown. Also: the output estimate never widens the overlap past P, and an output that ended before N
gives no output overlap (theone #137265: two encoder-input writes are not two emissions)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("RADIO_MANIFESTS", "/tmp/radio-boundary-test")
from radio import classify
from replay import check_gaps, WindowError
SR = 44100; P = 499160 * 3600 * SR + 123457

def gate(a, b, c):
    try:
        check_gaps(a, b, [c]); return "ok"
    except WindowError as e:
        return e.code

bad = 0
def t(name, got, want):
    global bad; ok = got == want; bad += not ok; print("PASS" if ok else "FAIL", name, got)

e = classify(P - 1, P); t("N=P-1 overlap", (e["predecessor_boundary"], e["overlap_to_sample"]), ("overlap", P))
t("N=P-1 overlap is [N,P): one sample", e["overlap_to_sample"] - (P - 1), 1)
e = classify(P, P); t("N=P contiguous", (e["predecessor_boundary"], e["gap_from_sample"]), ("measured", P))
c = {"sample": P, "why": "x", **e}; t("N=P: [P-1,P+1) replayable (empty gap)", gate(P - 1, P + 1, c), "ok")
e = classify(P + 1, P); t("N=P+1 gap", (e["predecessor_boundary"], e["gap_from_sample"]), ("measured", P))
c = {"sample": P + 1, "why": "x", **e}
t("N=P+1: [P,P+1) refused, gap", gate(P, P + 1, c), 5)
t("N=P+1: [P-1,P) ok", gate(P - 1, P, c), "ok")
t("N=P+1: [P+1,P+2) ok", gate(P + 1, P + 2, c), "ok")
t("no P: unknown", classify(P, None)["predecessor_boundary"], "unknown")
e = classify(P - 4 * SR, P, out=P + 500)
t("output est past P clipped to P", e["encoder_output_overlap_to_sample_est"], P)
e = classify(P - 4 * SR, P, out=P - SR)
t("output est inside overlap", e["encoder_output_overlap_to_sample_est"], P - SR)
e = classify(P - 4 * SR, P, out=P - 5 * SR)
t("output ended before N: no output overlap", "encoder_output_overlap_to_sample_est" in e, False)
t("overlap evidence label", e["overlap_evidence"], "encoder_input")
sys.exit(bad)
