"""Split masking results by whether the note's pitch class is a tone of the chord sounding at its onset (markedet,
board #138471), and pair before/after rows of the same appearance note by note (theone, #138470).
usage: masking_split.py OUT.jsonl [BEFORE.jsonl]"""
import sys, os, json, collections, numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import synth, voice
from synth import movement

def rows(f):
    d = {}
    for l in open(f):
        r = json.loads(l); d[(r["hour"], r["k"])] = r     # a later rerun of the same appearance replaces the earlier
    return d

def tag(r):
    """pitch class of each note in the bed's chord at its onset: True/False, None if counts do not match."""
    hour = r["hour"]; mv = movement(hour); L, beat = mv["slot"], 60.0 / mv["bpm"]
    ms = synth.motif_slots(mv, set(voice.phrase_slots(hour)))
    i = ms[r["k"]]
    var, notes = synth.motif_notes(mv, synth.chord_for(mv, i)[0], r["k"])
    at0 = hour * 3600 + i * L + beat
    if len(notes) != len(r["notes"]):
        return None
    out = []
    for m, st, _ in notes:
        t = at0 + st * beat / 2
        si = int((t - hour * 3600) // L)
        pcs = {c % 12 for c in synth.chord_for(mv, si)[1]}
        out.append(m % 12 in pcs)
    return out

def main():
    A = rows(sys.argv[1])
    c = collections.defaultdict(lambda: collections.Counter()); mb = collections.defaultdict(list)
    fx = collections.defaultdict(list)
    for r in A.values():
        t = tag(r)
        if t is None:
            c["skip"]["n"] += 1; continue
        grp = "night/noon" if r["hour"] % 24 in (1, 4, 13, 16, 19, 22) else "%02d" % (r["hour"] % 24)
        for n, inch in zip(r["notes"], t):
            k = (grp, "chord-tone" if inch else "non-chord")
            c[k]["n"] += 1; c[k]["found"] += n["found"]; c[k]["false"] += n["false"]
            c[k]["clean"] += n["found"] and not n["false"]; mb[k].append(n["mbr_db"])
            if n.get("bed_flux_db") is not None:
                fx[(grp, "found" if n["found"] else "missed")].append(n["bed_flux_db"])
    for k in sorted(c):
        if k == "skip": print("appearances skipped (note count mismatch):", c[k]["n"]); continue
        v = c[k]
        print("%-10s %-10s notes %3d found %3d (%2.0f%%) false %2d found-and-not-false %3d  mbr median %5.1f dB" % (
            k[0], k[1], v["n"], v["found"], 100 * v["found"] / v["n"], v["false"], v["clean"], np.median(mb[k])))
    for k in sorted(fx):
        v = np.array(fx[k])
        print("bed flux at onset  %-10s %-6s notes %3d  median %5.1f dB  p75 %5.1f  share > 0 dB %2.0f%%" % (
            k[0], k[1], len(v), np.median(v), np.percentile(v, 75), 100 * (v > 0).mean()))
    if len(sys.argv) > 2:
        B = rows(sys.argv[2]); tr = collections.Counter(); moved = same = 0
        for key in sorted(set(A) & set(B)):
            a, b = B[key], A[key]                      # before, after
            if [n["hz"] for n in a["notes"]] == [n["hz"] for n in b["notes"]]:
                same += a["notes"] == b["notes"]; continue
            moved += 1
            for x, y in zip(a["notes"], b["notes"]):
                tr["found %s->%s" % ("Y" if x["found"] else "n", "Y" if y["found"] else "n")] += 1
                tr["false %s->%s" % ("Y" if x["false"] else "n", "Y" if y["false"] else "n")] += 1
                tr["mbr up"] += y["mbr_db"] > x["mbr_db"]
        print("\npaired before/after: %d appearances moved an octave, %d unmoved with identical rows" % (moved, same))
        for k in sorted(tr): print("  ", k, tr[k])

main()
