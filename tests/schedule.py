"""/schedule.json must list the phrases the worker actually renders (#1043).
Compares every cached phrase (voice_cache/<hour>/<slot>.json) with schedule() for that hour:
same slot set, time, singer and text (a gate fallback may turn words into a vocalise; those are counted apart)."""
import glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import radio, voice
ok = bad = fb = 0
for d in sorted(glob.glob(os.path.join(voice.CACHE, "*")))[-6:]:
    h = int(os.path.basename(d))
    sch = {round(p["at_utc"], 1): p for p in radio.schedule(h * 3600 + 1, 1)["movements"][0]["voice"]}
    for f in glob.glob(os.path.join(d, "*.json")):
        m = json.load(open(f))
        p = sch.get(round(m["start_utc"], 1))
        if (m.get("asr") or {}).get("fallback"):
            fb += 1
            ok += p is not None
            continue
        good = p is not None and p["singer"] == m["body"] and (p["lyrics"] or p["vocalise"]) == m["lyrics"]
        ok += good; bad += not good
        if not good:
            print("MISMATCH", h, m["slot"], m["lyrics"], p)
print("cached phrases matched %d, mismatched %d (gate fallbacks %d)" % (ok, bad, fb))
sys.exit(1 if bad or ok == 0 else 0)
