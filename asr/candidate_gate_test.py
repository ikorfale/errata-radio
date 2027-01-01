#!/usr/bin/env python3
"""sing_words(): understood words stay; a garbled line is swapped for another with as many syllables; three garbled lines or no
recogniser end as a vocalise. Argument: module path (to show that a broken version fails)."""
import importlib.util, os, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
sp = importlib.util.spec_from_file_location("vw", sys.argv[1] if len(sys.argv) > 1 else R + "/asr/candidate_worker.py")
vw = importlib.util.module_from_spec(sp); sp.loader.exec_module(vw)
LINE, bad = "The harbour is calm.", 0
# name, what the recogniser answers on each try ("=": exactly the line being sung), tries expected, words kept
CASES = (("clear", ["="], 1, True), ("second line clear", ["Lyk tydensheim", "="], 2, True),
         ("all garbled", ["Lyk", "", "Fouloseto"], 3, False), ("no recogniser", [None], 1, False), ("recogniser dies", ["Lyk", None], 2, False))
for name, answers, ntries, keep in CASES:
    sung, it = [], iter(answers)
    vw.sing = lambda body, midi, beats, text, bpm, tmp: sung.append(text) or len(sung)
    vw.heard = lambda x, tmp: (lambda a: sung[-1] if a == "=" else a)(next(it))
    p = {"lyrics": LINE, "midi": [60] * 5, "hour": 1, "slot": 2, "words": True, "daypart": "noon", "body": "female", "bpm": 80}
    vw._syl.clear()
    out = vw.sing_words(p, [1] * 5, None)
    a, tried = p["asr"], [t["line"] for t in p["asr"]["tries"]]
    ok = (p["words"] == keep and a["fallback"] == (not keep) and len(tried) == ntries == len(set(tried)) and tried[0] == LINE
          and all(vw.nsyl(t) == 5 for t in tried) and p["lyrics"] == sung[-1] and out == len(sung)      # what is returned is what is described
          and (p["lyrics"] == tried[-1] if keep else set(p["lyrics"][:-1].split()) <= {"ah", "oh", "ooh", "ay", "ee", "oo"})
          and p.get("sung_as_written", LINE) == LINE)
    bad += not ok
    print("ok  " if ok else "FAIL", name, "->", repr(p["lyrics"]), tried)
sys.exit(bad > 0)
