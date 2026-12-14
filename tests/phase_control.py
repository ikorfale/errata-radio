"""Phase control for the repeat defect (theone, board #138971; follows tests/repeat_control.py).

Same 80-bpm score, envelope and gain as repeat_control.py; only the second attack's initial phase changes:
  reset    second lead starts at phase 0 (what synth.lead does live)
  matched  second lead starts at the first note's running phase at re-entry (all three harmonics follow);
           14.12: phi0 = ph[n0-1], so the first rendered sample has the old tail's phase at n0 (before: one
           sample ahead, see the boundary invariant in vibrato_control.py)
Raw in-band rise (amp_db) is printed before the frozen gate is applied. If the phase explanation is right,
matched must recover the rise at the pitches where reset fails, with no gain change.
Negative control: the one-attack tie must still give found 1 of 1 (first slot only).
The lead copy below is checked sample-for-sample against synth.lead at phase 0, so this tests the live voice.
usage: python3 tests/phase_control.py [MIDI ...]   (default: 60-84)"""
import sys, os, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from masking import SR
import synth
from repeat_control import place, scored, SLOT, RING


def lead_phase(hz, n, phi0):
    t = np.arange(n) / SR
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5.2 * t) * np.clip((t - 0.25) * 3, 0, 1)
    ph = phi0 + 2 * np.pi * np.cumsum(hz * vib) / SR
    s = np.sin(ph) + 0.28 * np.sin(2 * ph) + 0.08 * np.sin(3 * ph)
    s *= synth.env(n, 0.035, min(0.5, n / SR * 0.5))
    return np.stack([s, s]) * 0.5, ph


def main():
    midis = [int(m) for m in sys.argv[1:]] or list(range(60, 85))
    n1 = int((SLOT + RING) * SR)
    chk = np.max(np.abs(lead_phase(440.0, n1, 0.0)[0] - synth.lead(440.0, n1, None)))
    print("copy vs synth.lead at phase 0: max diff %.2e" % chk)
    assert chk < 1e-12
    t1, t2 = 1.0, 1.0 + SLOT
    k = int(t2 * SR) - int(t1 * SR)
    res = {"reset": 0, "matched": 0, "tie": 0}
    print("MIDI  reset amp2 found | matched amp2 found | tie found(1st,2nd)")
    for m in midis:
        hz = synth.midi_hz(m); lo, hi = hz / 2 ** (3 / 12), hz * 2 ** (3 / 12)
        first, ph = lead_phase(hz, n1, 0.0)
        row = []
        for mode, phi0 in (("reset", 0.0), ("matched", float(ph[k - 1]))):
            x = np.zeros(int(4 * SR)); place(x, first, t1); place(x, lead_phase(hz, n1, phi0)[0], t2)
            a = [scored(x, hz, t, lo, hi) for t in (t1, t2)]
            both = a[0][0] and a[1][0]; res[mode] += both
            row.append("%7.1f %5s" % (a[1][2], "2/2" if both else "%d/2" % (a[0][0] + a[1][0])))
        tie = np.zeros(int(4 * SR)); place(tie, lead_phase(hz, int((2 * SLOT + RING) * SR), 0.0)[0], t1)
        b = [scored(tie, hz, t, lo, hi)[0] for t in (t1, t2)]
        res["tie"] += (b[0] and not b[1])
        print("%4d %s | %s | %d,%d" % (m, row[0], row[1], b[0], b[1]))
    n = len(midis)
    print("repeat both found: reset %d/%d, matched %d/%d; tie correct %d/%d" % (res["reset"], n, res["matched"], n, res["tie"], n))


if __name__ == "__main__":
    main()
