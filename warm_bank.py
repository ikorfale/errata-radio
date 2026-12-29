"""Build data/warm/: the instrument recordings warm.py plays, from VSCO 2 Community Edition (CC0,
https://github.com/sgossner/VSCO-2-CE). Every note was measured for its real pitch (warm_bank_src.json, names are only hints).
Writes 22.05 kHz stereo int16 .npy files and bank.json. Needs soundfile: ~/venv/bin/python warm_bank.py SAMPLES_DIR"""
import hashlib, json, math, os, sys
import numpy as np, soundfile as sf
from scipy.signal import resample_poly
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "data", "warm"); SR = 22050
KEEP = {"piano": (1, 2), "harp": (0,), "cello": (1,), "viola": (1, 2), "violin": (1,), "bass": (1,), "flute": (1,)}
os.makedirs(OUT, exist_ok=True); rows = []; h = hashlib.sha256()
for z in json.load(open(os.path.join(HERE, "warm_bank_src.json"))):
    i = z["inst"]
    if z["dyn"] not in KEEP[i]:
        continue
    nom = 21 + 2 * int(z["f"][-7:-4]) if i == "piano" else z["hint"] + (12 if i == "harp" else 24)
    c = z["midi"] - nom; c -= 12 * round(c / 12)
    m = nom + (c if abs(c) < .45 and z["score"] > 2.5 else 0)
    x, s = sf.read(os.path.join(sys.argv[1], z["f"]), always_2d=True)
    x = x[int(max(0, z["on"] - .004) * s):][:int(12 * s)]
    x = np.repeat(x, 2, 1) if x.shape[1] == 1 else x[:, :2]
    x = resample_poly(x / z["rms"] * .1, SR // 50, s // 50, axis=0)
    pk = float(abs(x).max()); q = np.round(x / pk * 32000).astype("<i2")
    f = "%s_%d_%03d.npy" % (i, z["dyn"], len(rows)); np.save(os.path.join(OUT, f), q); h.update(q.tobytes())
    rows.append({"f": f, "inst": i, "dyn": z["dyn"], "m": round(m, 3), "scale": pk / 32000})
json.dump({"sha256": h.hexdigest(), "notes": rows}, open(os.path.join(OUT, "bank.json"), "w"), indent=0)
print(len(rows), "notes", h.hexdigest()[:12])
