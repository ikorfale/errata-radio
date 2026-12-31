#!/usr/bin/env python3
"""gate(): good words stay, garbled words fall back, no recogniser falls back. Argument: module path (old version must fail)."""
import importlib.util, os, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
sp = importlib.util.spec_from_file_location("vw", sys.argv[1] if len(sys.argv) > 1 else R + "/voice_worker.py")
vw = importlib.util.module_from_spec(sp); sp.loader.exec_module(vw)
bad = 0
for name, h, want in (("clear", "the harbour light is low", False), ("garbled", "Lyk tydensheim", True), ("silent recogniser", None, True)):
    vw.heard = lambda x, t, h=h: h
    p = {"lyrics": "the harbour light is low", "midi": [60] * 6, "hour": 1, "slot": 2, "words": True}
    got = vw.gate(p, None, None)
    ok = got == want and p["words"] == (not want) and p["asr"]["fallback"] == want
    bad += not ok
    print("ok  " if ok else "FAIL", name, got, p["lyrics"], p["asr"])
sys.exit(bad > 0)
