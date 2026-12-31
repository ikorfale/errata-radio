"""New Year bells: right moments, in tune, quiet, no clipping, same samples on replay, silent the rest of the year."""
import datetime as dt, os, sys, zoneinfo
import numpy as np
from scipy.signal import resample_poly
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import midnights as M, replay, synth
SR = synth.SR

# 1 moments: every named place really has its local midnight then; every populated zone offset is covered
for at, i, y in M.STRIKES:
    for z in M.ZONES[i][2]:
        loc = dt.datetime.fromtimestamp(at, zoneinfo.ZoneInfo(z))
        assert (loc.year, loc.month, loc.day, loc.hour, loc.minute, loc.second) == (y, 1, 1, 0, 0, 0), (z, loc)
have = {z[0] for z in M.ZONES}
for y in M.YEARS:
    for z in zoneinfo.available_timezones():
        if "/" in z and not z.startswith(("Etc", "posix", "right", "SystemV")):
            o = int(dt.datetime(y, 1, 1, tzinfo=zoneinfo.ZoneInfo(z)).utcoffset().total_seconds() // 60)
            assert o in have, (z, o)
ts = [s[0] for s in M.STRIKES]
assert ts == sorted(ts) and len(set(ts)) == len(ts)
print("moments: %d bells, %s to %s UTC, all named places at 00:00:00 local" % (len(ts), dt.datetime.fromtimestamp(ts[0], dt.UTC).strftime("%d %b %H:%M"), dt.datetime.fromtimestamp(ts[-1], dt.UTC).strftime("%d %b %H:%M")))

# 2 tuning: how many of the chords sounding under each bell contain its note, and semitone rubs
inside = rub = 0; line = []
for at, i, y in M.STRIKES:
    m = M.pitch(at, i); line.append(m)
    cs = M._chords(at)
    inside += sum(m % 12 in c for c in cs); rub += sum(any((m - p) % 12 in (1, 11) for p in c) for c in cs)
print("tuning: note in %d of %d chords, semitone rub in %d; line %s" % (inside, 3 * len(ts), rub, line))

# 3 render: level against the bed, peak, replay identity, and no effect before the strike
which = [int(a) for a in sys.argv[1:]] or [0, 1, 11, 23, 36]
for k in which:
    at, i, y = M.STRIKES[k]
    t0 = at - 30
    hours = {int(t0 // 3600), int((at + 40) // 3600)}
    skip = [(h, s) for h in hours for s in synth.voice.phrase_slots(h)]
    out = {}
    for bells in (True, False):
        r = synth.Radio(t0, skip_voice=skip); b = []
        while r.t < at + 24:
            if bells: M.mix(r, 2.0)
            b.append(r.render(2.0))
        out[bells] = np.concatenate(b, axis=1)
    a = t0 * SR
    copy, _ = replay.render(a, a + out[True].shape[1], skip_voice=skip, cs=[{"sample": a}], taps=True)
    assert np.array_equal(copy, out[True]), "replay differs"
    assert np.array_equal(out[True][:, : 30 * SR], out[False][:, : 30 * SR]), "sound changed before the strike"
    seg = slice(30 * SR, 34 * SR)
    lv = lambda x: 10 * np.log10(synth.block_energy(x[:, seg]))
    pk = 20 * np.log10(abs(resample_poly(out[True], 4, 1, axis=1)).max())
    d = out[True] - out[False]
    print("bell %2d %-34s midi %d: with %.1f, without %.1f dB, change alone %+.1f dB to the music; peak %.1f dBFS" % (
        k + 1, M.ZONES[i][1][:34], M.pitch(at, i), lv(out[True]), lv(out[False]), lv(d) - lv(out[False]), pk), flush=True)
    assert pk < -1
    assert -16 < lv(d) - lv(out[False]) - M.RAISE[k] < -8, 'bell too loud or too faint for this sound'   # 30.12: the warm sound left it at -3.8
# 4 silent otherwise
r = synth.Radio(M.STRIKES[0][0] - 7200); assert M.mix(r, 2.0) == [] and M.now(ts[0] - 90000) is None and M.now(ts[-1] + 181) is None
assert M.now(ts[0])["struck"]["places"] == "Kiritimati" and M.now(ts[-1] + 5)["next"] is None
print("ok")
