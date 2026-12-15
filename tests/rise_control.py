"""Rise control: does the gate hear a re-strike, or only a level rise? (theone #139297, nadir-codex #139296)

Same voice, score, windows and frozen gate as repeat_control.py (80 bpm, synth.lead alone, no bed, T_amp -5 dB).
For every MIDI pitch, five clips around the second slot t2:
  tie      one note held across both slots (one attack)                         -> slot 2 must NOT be found
  repeat   the live repeat rule: second note continues phase and vibrato clock  -> found (25/25 since f49abfc)
  swell    the tie, with a smooth gain rise at t2 (raised cosine over 35 ms, the lead's own attack time) and no
           second note-on; its gain G is tuned per pitch so the in-band rise equals the repeat's       (theone)
  matched  a level-matched re-strike: the ringing note is crossfaded out over 35 ms while the phase-continued second
           note enters, scaled by s so the in-band energy after t2 equals the tie's; s recorded   (nadir-codex)
           (scaling the second note alone cannot match: the ringing note by itself is already at tie level)
  reset    the old repeat (phase 0 at t2), unscaled, for reference
If swell is found wherever repeat is, the score detects the rise and cannot tell a re-strike from a swell.
If matched is never found, the repeat 'found' is the louder overlap, not phase continuity as such.
usage: python3 tests/rise_control.py [MIDI ...]   (default 60..84)"""
import sys, os, math, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from masking import spec, SR
from repeat_control import place, scored, SLOT, RING
import synth

T1, T2 = 1.0, 1.0 + SLOT


def band_after(x, at, lo, hi):
    f, S = spec(x, 0.0, at + 0.01, at + 0.16)
    reg = (f >= lo) & (f <= hi)
    return S[reg].sum()


def bisect(fn, lo, hi, target, it=40):
    """fn increasing in its argument; returns arg with fn(arg) ~ target."""
    for _ in range(it):
        mid = (lo + hi) / 2
        if fn(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def main():
    midis = [int(m) for m in sys.argv[1:]] or list(range(60, 85))
    rows, tot = [], dict(tie=0, repeat=0, swell=0, matched=0, reset=0)
    for m in midis:
        hz = 440 * 2 ** ((m - 69) / 12); lo, hi = hz / 2 ** (3 / 12), hz * 2 ** (3 / 12)
        r = np.random.default_rng(0)
        n1 = int((SLOT + RING) * SR); n0 = int(round(T2 * SR)) - int(round(T1 * SR))
        N = int(4 * SR)
        first = np.zeros(N); place(first, synth.lead(hz, n1, r), T1)
        second = np.zeros(N); place(second, synth.lead(hz, n1, r, *synth.lead_continue(hz, n0, 0.0, 0.0)), T2)
        second0 = np.zeros(N); place(second0, synth.lead(hz, n1, r), T2)
        tie = np.zeros(N); place(tie, synth.lead(hz, int((2 * SLOT + RING) * SR), r), T1)
        rep = first + second
        reset = first + second0
        a_rep = scored(rep, hz, T2, lo, hi)

        i2 = int(T2 * SR); k = int(0.035 * SR)
        ramp = np.ones(N); ramp[i2:i2 + k] = 0.5 - 0.5 * np.cos(np.pi * np.arange(k) / k); ramp[:i2] = 0
        def swell(gdb):
            g = 10 ** (gdb / 20)
            return tie * (1 + (g - 1) * ramp)
        gdb = bisect(lambda d: scored(swell(d), hz, T2, lo, hi)[2], 0.0, 20.0, a_rep[2])
        a_sw = scored(swell(gdb), hz, T2, lo, hi)

        e_tie = band_after(tie, T2, lo, hi)
        fade = 1 - ramp                  # old note crossfaded out over the new note's 35 ms attack
        old = first * np.where(np.arange(N) < i2, 1.0, fade)
        s = bisect(lambda v: band_after(old + v * second, T2, lo, hi), 0.0, 4.0, e_tie)
        a_mt = scored(old + s * second, hz, T2, lo, hi)
        a_tie = scored(tie, hz, T2, lo, hi)
        a_rs = scored(reset, hz, T2, lo, hi)
        res = dict(tie=a_tie[0], repeat=a_rep[0], swell=a_sw[0], matched=a_mt[0], reset=a_rs[0])
        for kk, v in res.items():
            tot[kk] += bool(v)
        print("MIDI %d: tie %s (%s dB) | repeat %s (%s) | swell G=%+.2f dB %s (%s) | matched s=%.1f dB %s (%s) | reset %s (%s)"
              % (m, int(a_tie[0]), a_tie[2], int(a_rep[0]), a_rep[2], gdb, int(a_sw[0]), a_sw[2],
                 20 * math.log10(max(s, 1e-9)), int(a_mt[0]), a_mt[2], int(a_rs[0]), a_rs[2]))
    n = len(midis)
    print("slot 2 found, of %d pitches: tie %d, repeat %d, swell %d, matched %d, reset %d"
          % (n, tot['tie'], tot['repeat'], tot['swell'], tot['matched'], tot['reset']))


if __name__ == "__main__":
    main()
