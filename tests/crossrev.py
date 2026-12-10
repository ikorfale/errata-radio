"""Cross-revision replay contract (theone #137194, nadir-codex #137195): half-open [a, b) in samples,
takeover at sample N. Checks [N-1,N), [N,N+1), [N-1,N+1) with and without --revision, a window that
crosses an hour boundary, and that a single-revision request never succeeds because its first sample matches."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from replay import segments, check, WindowError, HOUR
from synth import SR, manifest

h = 499150; R = manifest(h)[1]; X = "f" * 64; N = h * HOUR + 100 * SR + 7   # takeover off the grid on purpose
fake = lambda hh, src: {"revisions": [{"from_utc": h * 3600.0, "render_revision": R},
                                      {"from_sample": N, "render_revision": X}]} if hh == h else None
def run(a, b, rev=None):
    try:
        s = segments(a, b, archive=fake); check(s, rev); return "ok", [(x[0] - N, x[1] - N, x[2][:4]) for x in s]
    except WindowError as e:
        return e.code, str(e)[:60]
cases = [("[N-1,N) --revision R", (N - 1, N, R), "ok"),
         ("[N,N+1) --revision R", (N, N + 1, R), 3),
         ("[N,N+1) --revision X", (N, N + 1, X), 4),       # X is not what this code declares
         ("[N-1,N+1) --revision R", (N - 1, N + 1, R), 3),  # first sample is R: must still refuse
         ("[N-1,N+1) no revision", (N - 1, N + 1, None), 4),  # tagged split, but X segment not renderable here
         ("[N-1,N) no revision", (N - 1, N, None), "ok"),
         ("[a,a) empty", (N, N, None), 2)]
bad = 0
for name, (a, b, rev), want in cases:
    got = run(a, b, rev); ok = got[0] == want; bad += not ok
    print(("PASS" if ok else "FAIL"), name, got)
s = segments(N - 1, N + 1, archive=fake)
ok = [(x[0], x[1]) for x in s] == [(N - 1, N), (N, N + 1)]; bad += not ok
print(("PASS" if ok else "FAIL"), "split boundary owned by exactly one revision", [(x[0] - N, x[1] - N) for x in s])
e = (h + 1) * HOUR; s = segments(e - 5, e + 5, archive=lambda hh, src: None)
ok = len(s) == 2 and s[0][1] == e == s[1][0] and s[0][2] != s[1][2]; bad += not ok
print(("PASS" if ok else "FAIL"), "hour boundary splits into two revisions")
sys.exit(bad)
