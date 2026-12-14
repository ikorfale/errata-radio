"""Vibrato control for the matched-phase slope (theone, board #139020; follows tests/phase_control.py).

phase_control.py 'matched' recovered every repeat (25/25) but the raw rise slid from about +4.6 dB (MIDI 63-68)
to +3.5 dB (MIDI 84). Guess: the new note's vibrato restarts from zero while the old tail's is running, so the
two drift apart, faster at higher pitch. Here the carrier phase is matched at re-entry in every run and the
envelopes are the same; only the second note's vibrato trajectory changes:
  restart  vibrato clock starts at the new attack (what synth.lead does; = phase_control 'matched')
  shared   the new note continues the old note's vibrato clock across the overlap (same trajectory)
  novib    no vibrato on either note (sanity: if the slope remains here too, look at detector/envelope)
Printed: raw in-band rise amp2 (dB, before the gate) and old/new relative phase (deg, wrapped) at 10, 80, 160 ms
after the attack, i.e. across the scoring window (10-160 ms).
Prediction (theone): relative phase diverges after the attack only in 'restart'; if amp2 still falls with pitch in
'shared', the slope is not vibrato drift.
Boundary invariant (nadir-codex, board #139038), checked at every pitch before anything is scored: with n0 the
first sample of the repeat, the phase the new note renders n0 with equals the old tail's phase at n0 (mod 2 pi).
ph[i] already includes increment i, so the start is phi0 = ph_old[n0-1]: the new note then advances by its own
first increment. 14.12 fix: before, phi0 extrapolated ph_old[n0], putting the new note one sample ahead (the
constant +2.1 deg at MIDI 60, +8.5 at 84 in shared/novib). The old start is kept as a negative control and must
fail the check. In 'restart' the invariant holds only up to the difference of the two vibrato increments at n0
(a restart is a different contract); that residual is printed, not asserted.
usage: python3 tests/vibrato_control.py [MIDI ...]   (default: 60-84)"""
import sys, os, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from masking import SR
import synth
from repeat_control import place, scored, SLOT, RING


def voice(hz, n, phi0, t0, vib_on=True):
    """synth.lead with a start phase phi0 and a vibrato clock starting at t0 seconds (t0=0: synth.lead)."""
    t = np.arange(n) / SR + t0
    vib = 1 + (0.004 * np.sin(2 * np.pi * 5.2 * t) * np.clip((t - 0.25) * 3, 0, 1) if vib_on else 0 * t)
    ph = phi0 + 2 * np.pi * np.cumsum(hz * vib) / SR
    s = np.sin(ph) + 0.28 * np.sin(2 * ph) + 0.08 * np.sin(3 * ph)
    s *= synth.env(n, 0.035, min(0.5, n / SR * 0.5))
    return np.stack([s, s]) * 0.5, ph


TOL = 1e-9   # rad; float error only


def wrapd(x):
    return (x + np.pi) % (2 * np.pi) - np.pi


def boundary(ph_old, ph_new, n0):
    """phase the new note renders sample n0 with, minus the old tail's phase at n0 (rad, wrapped)."""
    return float(wrapd(ph_new[0] - ph_old[n0]))


def main():
    midis = [int(m) for m in sys.argv[1:]] or list(range(60, 85))
    n1 = int((SLOT + RING) * SR)
    chk = np.max(np.abs(voice(440.0, n1, 0.0, 0.0)[0] - synth.lead(440.0, n1, None)))
    print("copy vs synth.lead: max diff %.2e" % chk); assert chk < 1e-12
    t1, t2 = 1.0, 1.0 + SLOT
    k = int(t2 * SR) - int(t1 * SR)
    probe = [int(ms * SR / 1000) for ms in (10, 80, 160)]
    modes = ("restart", "shared", "novib")
    amps = {m: [] for m in modes}; found = {m: 0 for m in modes}; worst = {m: 0.0 for m in modes}; neg = 0
    print("MIDI | " + " | ".join("%s amp2  dphi@10/80/160ms" % m for m in modes))
    for m in midis:
        hz = synth.midi_hz(m); lo, hi = hz / 2 ** (3 / 12), hz * 2 ** (3 / 12)
        row = []
        for mode in modes:
            vib_on = mode != "novib"
            first, ph1 = voice(hz, n1, 0.0, 0.0, vib_on)
            t0 = k / SR if mode == "shared" else 0.0
            second, ph2 = voice(hz, n1, float(ph1[k - 1]), t0, vib_on)
            b = boundary(ph1, ph2, k); worst[mode] = max(worst[mode], abs(b))
            if mode != "restart":
                assert abs(b) < TOL, (m, mode, b)
                old = voice(hz, n1, float(ph1[k - 1] + (ph1[k - 1] - ph1[k - 2])), t0, vib_on)[1]
                neg += abs(boundary(ph1, old, k)) > TOL   # the pre-14.12 start must fail
            x = np.zeros(int(4 * SR)); place(x, first, t1); place(x, second, t2)
            a = [scored(x, hz, t, lo, hi) for t in (t1, t2)]
            found[mode] += a[0][0] and a[1][0]; amps[mode].append(a[1][2])
            d = [((ph2[i] - ph1[k + i] + np.pi) % (2 * np.pi) - np.pi) * 180 / np.pi for i in probe]
            row.append("%6.2f  %+6.1f %+6.1f %+6.1f" % (a[1][2], *d))
        print("%4d | %s" % (m, " | ".join(row)))
    n = len(midis)
    print("boundary |new - old| at n0, worst over pitches: " + ", ".join("%s %.1e rad" % (m, worst[m]) for m in modes)
          + "; old one-sample-ahead start fails the check in %d of %d shared/novib runs" % (neg, 2 * n))
    assert neg == 2 * n
    for mode in modes:
        a = np.array(amps[mode]); sl = np.polyfit(np.array(midis, float), a, 1)[0] if n > 1 else float("nan")
        print("%-7s both found %d/%d  amp2 %.2f..%.2f dB  slope %+.3f dB/semitone" % (mode, found[mode], n, a.min(), a.max(), sl))


if __name__ == "__main__":
    main()
