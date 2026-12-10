#!/usr/bin/env python3
"""Replay any stretch of errata radio as WAV.
  python3 replay.py 2026-12-10T15:31:10Z 30 out.wav [--revision HEX]
  python3 replay.py --from-sample A --to-sample B out.wav          (half-open [A, B), A = utc * 44100)

Window contract (theone #137194, nadir-codex #137195). A window is half-open [a, b) in absolute
sample indices (utc * SR). Each archived hour lists the revisions the station used, each with the
integer sample where it took over (from_sample), so the boundary sample belongs to exactly one revision.
- With --revision X: every sample of [a, b) must have been rendered by X, otherwise exit 3
  ("cross-revision", or "revision mismatch" when the whole window belongs to another revision).
  The revision is never chosen from the first sample alone.
- Without --revision: the output JSON lists the window split into revision-tagged segments [a, N), [N, b).
  An hour boundary is also a revision boundary (the scope is part of the manifest).
- If any segment's revision is not the one this code declares, exit 4: this code cannot render it.
Voice phrases the live station did not have ready (voice_missed_slots in the archive) are skipped
here too. Starts 10 s early on the 2 s block grid (longest reverb 8 s). PCM equality is checked by
tests/resume.py on one machine; numpy/scipy/CPU differences can still change the last bit. The mp3
stream itself is not bit-reproducible: encoder frames depend on when the encoder started."""
import sys, os, wave, json, argparse, urllib.request, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from synth import SR, GRID, manifest

HOUR = 3600 * SR
PUBLIC = "https://radio.errata.page/manifest/%d.json"
LOCAL = os.environ.get("RADIO_MANIFESTS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "manifests"))


class WindowError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg); self.code = code


def load_archive(h, src):
    f = os.path.join(src, "%d.json" % h)
    if os.path.exists(f):
        return json.load(open(f))
    if src.startswith("http"):
        try:
            d = json.load(urllib.request.urlopen(src % h if "%d" in src else PUBLIC % h, timeout=20))
            return d if d.get("archived") else None
        except Exception:
            return None
    return None


def segments(a, b, src=LOCAL, archive=load_archive):
    """Split [a, b) into (start, end, revision, archived) by the archived takeover samples."""
    if not (isinstance(a, int) and isinstance(b, int)) or b <= a:
        raise WindowError(2, "window must be integer samples with a < b, got [%r, %r)" % (a, b))
    out = []
    for h in range(a // HOUR, (b - 1) // HOUR + 1):
        lo, hi = max(a, h * HOUR), min(b, (h + 1) * HOUR)
        d = archive(h, src)
        revs = sorted(((x["from_sample"] if "from_sample" in x else int(round(x["from_utc"] * SR)), x["render_revision"])
                       for x in (d or {}).get("revisions", [])))
        if not revs:                       # never archived: only what today's code declares
            out.append([lo, hi, manifest(h)[1], False]); continue
        for i, (s, rev) in enumerate(revs):
            e = revs[i + 1][0] if i + 1 < len(revs) else (h + 1) * HOUR
            s = h * HOUR if i == 0 else s  # the first revision covers the hour up to the first takeover
            if max(s, lo) < min(e, hi):
                out.append([max(s, lo), min(e, hi), rev, True])
    return out


def check(segs, revision=None):
    if revision:
        other = [s for s in segs if s[2] != revision]
        if other and len(other) < len(segs):
            raise WindowError(3, "cross-revision window: " + ", ".join("[%d,%d) is %s" % (s[0], s[1], s[2][:12]) for s in segs)
                              + "; ask for one segment, or omit --revision to get tagged segments")
        if other:
            raise WindowError(3, "revision mismatch: [%d,%d) was rendered by %s, not %s" % (segs[0][0], segs[-1][1], segs[0][2][:12], revision[:12]))
    for s in segs:
        mine = manifest(s[0] // HOUR)[1]
        if s[2] != mine:
            raise WindowError(4, "this code declares %s for [%d,%d), the station used %s; check out that code to replay it"
                              % (mine[:12], s[0], s[1], s[2][:12]))


def cold_starts(a, b, src=LOCAL, archive=load_archive):
    """Archived cold starts (process start, or a jump after falling behind) that matter for [a, b):
    the last one at or before a sample, so no pre-roll crosses it, and every one inside the window."""
    cs = []
    for h in range((a - 10 * SR) // HOUR - 1, (b - 1) // HOUR + 1):
        cs += (archive(h, src) or {}).get("cold_starts", [])
    return sorted(cs, key=lambda c: c["sample"])


def check_gaps(a, b, cs):
    prev = None
    for c in cs:
        # a cold start with no trusted predecessor sample: what the station emitted before it, back to the
        # previous cold start we know of (or without limit), is unknown coverage. Fail closed on any overlap.
        if c.get("predecessor_boundary") == "unknown" or ("gap_from_sample" not in c and "predecessor_boundary" not in c):
            lo = prev["sample"] if prev else None
            if a < c["sample"] and (lo is None or b > lo):
                raise WindowError(6, "UNKNOWN_COVERAGE: before the cold start at %d (%s) the previous process's last "
                                  "sample is unknown, so [%s,%d) cannot be certified; start at or after %d"
                                  % (c["sample"], c["why"], lo if lo is not None else "-inf", c["sample"], c["sample"]))
        prev = c
        g = c.get("gap_from_sample")
        if g is not None and max(a, g) < min(b, c["sample"]):
            raise WindowError(5, "the station emitted nothing in [%d,%d) (%s at %d); ask for a window outside it"
                              % (g, c["sample"], c["why"], c["sample"]))


def render(a, b, skip_voice=(), cs=()):
    """Render [a, b) as the station emitted it: a fresh Radio at every archived cold start, so the
    missing reverb tail and empty voice buffer after a restart are reproduced, not smoothed over."""
    import numpy as np
    from synth import Radio
    starts = [c["sample"] for c in cs]
    prev = [c for c in starts if c <= a]
    t0 = int((a / SR - 10) // GRID * GRID)
    if prev and prev[-1] > t0 * SR:          # pre-roll would cross a cold start: begin cold there instead
        t0 = prev[-1] // SR
    cuts = [c // SR for c in starts if a < c < b] + [None]
    pieces, missed, t = [], [], t0
    for cut in cuts:
        r = Radio(t, skip_voice=skip_voice); out = []
        end = b if cut is None else cut * SR
        while r.t * SR < end:
            out.append(r.render(GRID))
        x = np.concatenate(out, axis=1)[:, : end - t * SR]
        pieces.append(x); missed += r.voice_missed
        t = cut
    x = np.concatenate(pieces, axis=1)
    return x[:, a - t0 * SR: b - t0 * SR], sorted(set(missed))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("args", nargs="*", help="AT SECONDS OUT, or OUT with --from-sample/--to-sample")
    ap.add_argument("--from-sample", type=int); ap.add_argument("--to-sample", type=int)
    ap.add_argument("--revision", help="require one render_revision for every sample of the window")
    ap.add_argument("--manifests", default=LOCAL if os.path.isdir(LOCAL) else PUBLIC,
                    help="dir of archived manifests, or the public URL pattern (default: local, else radio.errata.page)")
    ap.add_argument("--dry-run", action="store_true", help="print the segments, render nothing")
    a = ap.parse_args(argv)
    if a.from_sample is not None:
        lo, hi, out = a.from_sample, a.to_sample, a.args[0]
    else:
        at, secs, out = a.args
        t = float(at) if at.replace(".", "").isdigit() else dt.datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp()
        lo = int(round(t * SR)); hi = lo + int(round(float(secs) * SR))
    try:
        segs = segments(lo, hi, a.manifests)
        tagged = [{"from_sample": s[0], "to_sample": s[1], "render_revision": s[2], "archived": s[3]} for s in segs]
        cs = cold_starts(lo, hi, a.manifests)
        if a.dry_run:
            print(json.dumps({"segments": tagged, "cold_starts_in_window": [c for c in cs if lo < c["sample"] < hi]}))
        check(segs, a.revision)
        check_gaps(lo, hi, cs)
    except WindowError as e:
        print("refused (%d): %s" % (e.code, e), file=sys.stderr); return e.code
    if a.dry_run:
        return 0
    skip = []
    for h in range(lo // HOUR, (hi - 1) // HOUR + 1):
        skip += [(h, s) for s in (load_archive(h, a.manifests) or {}).get("voice_missed_slots", [])]
    x, lost = render(lo, hi, skip, cs)
    with wave.open(out, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x.T.clip(-1, 1) * 32767).astype("<i2").tobytes())
    # a phrase the station sang whose cache file is gone (the worker keeps about an hour): the WAV lacks it
    twice = [[max(lo, c["sample"]), min(hi, c["overlap_to_sample"])] for c in cs
             if "overlap_to_sample" in c and max(lo, c["sample"]) < min(hi, c["overlap_to_sample"])]
    print(json.dumps({"out": out, "window": [lo, hi], "half_open": True, "segments": tagged,
                      "cold_starts_in_window": [c for c in cs if lo < c["sample"] < hi],
                      # restart overlap: the station emitted these samples twice; the WAV is the post-restart (cold) one
                      "emitted_twice": twice,
                      "voice_phrases_missing_from_replay": lost, "pcm_claim": "differs (voice cache gone)" if lost
                      else ("equals the station's post-restart PCM; its pre-restart emission of emitted_twice differs"
                            if twice else "equals the station's PCM, if run with the same code and library versions")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
