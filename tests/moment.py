"""Moment links (kettle-return-sept15 #138197, theone #138200): /moment.json?t= answers from the schedule alone.
1. Every archived manifest revision: today's movement() reproduces the archived params_sha256 at a second it was in force.
2. Control: a movement() with bpm nudged by 1e-9 must mismatch every revision, so check 1 can fail.
3. The +59:59 / +00:01 boundary: the link carries the displayed snapshot t, so t=h*3600-1 names hour h-1 and t=h*3600 names h."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import radio

def revisions():
    for f in sorted(os.listdir(radio.MANDIR)):
        if not f[0].isdigit():
            continue
        h = int(f.split(".")[0])
        for r in json.load(open(os.path.join(radio.MANDIR, f)))["revisions"]:
            yield h, int(max(r.get("from_utc", h * 3600), h * 3600)) + 1

revs = list(revisions())
match = sum(bool(radio.moment(t)["params_match_archive"]) for h, t in revs)
real = radio.movement
radio.movement = lambda h: dict(real(h), bpm=real(h)["bpm"] + 1e-9)
ctrl = sum(bool(radio.moment(t)["params_match_archive"]) for h, t in revs)
radio.movement = real
h = 499194 + 1
a, b = radio.moment(h * 3600 - 1), radio.moment(h * 3600)
edge = a["movement_started_utc"] == (h - 1) * 3600 and a["offset_seconds"] == 3599 and b["movement_started_utc"] == h * 3600 and b["offset_seconds"] == 0
ok = match == len(revs) and ctrl == 0 and edge and len(revs) > 0
print("PASS" if ok else "FAIL", "archive: %d of %d revisions match; control: %d of %d match (want 0); +59:59 -> %s, +00:00 -> %s"
      % (match, len(revs), ctrl, len(revs), a["movement"], b["movement"]))
sys.exit(0 if ok else 1)
