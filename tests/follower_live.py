"""#1027 stage 3: the follower as built into synth.py, rendered for real. Same frame as follower_sim.py: hours of one
day, minutes 10/30/50, 40 s warm-up, LUFS of the last 20 s. Must reproduce the simulation on the same day (the sim
used the pre-saturator capture, this uses synth.Radio itself). Prints per-programme range of hour means."""
import sys, os, json, numpy as np
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
DAY = int(sys.argv[1]) if len(sys.argv) > 1 else 1765584000
MINS = (10, 30, 50)


def one(job):
    import synth
    from calib_lufs import lufs
    h, m = job; t1 = DAY + h * 3600 + m * 60
    r = synth.Radio(t1 - 40)
    post = [r.render(2.0) for _ in range(20)]
    return h, m, synth.movement(int(t1 // 3600))["daypart"], lufs(np.concatenate(post[-10:], axis=1))[0], r.fol_g


if __name__ == "__main__":
    with Pool(4) as p: res = p.map(one, [(h, m) for h in range(24) for m in MINS])
    tab = {}
    for h, m, dp, lu, g in res: tab.setdefault(h, {"dp": dp, "v": []})["v"].append(lu)
    per = {}
    for h, t in tab.items(): per.setdefault(t["dp"], []).append(np.mean(t["v"]))
    rng = {dp: round(float(np.ptp(v)), 2) for dp, v in per.items()}
    out = {"day": DAY, "range_hour_means_by_programme": rng, "max_range": max(rng.values()),
           "programmes_within_1.5": sum(v <= 1.5 for v in rng.values()),
           "mean_sd_inside_hour": round(float(np.mean([np.std(t["v"]) for t in tab.values()])), 2),
           "programme_mean_lufs": {dp: round(float(np.mean(v)), 2) for dp, v in per.items()}}
    print(json.dumps(out))
    json.dump(out, open(os.path.join(HERE, "out", "follower_live_%d.json" % DAY), "w"))
