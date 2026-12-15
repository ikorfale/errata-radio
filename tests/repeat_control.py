"""Repeat control for the motif gate (theone, board #138501; plan #1082).

Before any 'repeat' row of masking_gate.py is read, the picker must be shown to count attacks, not pitches:
  repeat  the same pitch struck twice, one slot apart: two attacks -> the gate must find BOTH slots;
  tie     the same pitch held across two slots: one attack -> the gate must find the first slot and NOT the second.
Uses the live motif voice (synth.lead) alone, no bed, at 80 bpm (0.75 s slots, the lead rings 0.6 s past its slot),
and the frozen gate of GATE_PREREG.md: pitch-class hit of the onset rise AND amp_db >= -5 (T_share 0 does not bind),
equal 0.15 s windows before/after the onset (MASK_EQ=1). A pass says the picker can tell a re-attack from a held note
in a clean signal; it says nothing about the mix.
usage: python3 tests/repeat_control.py [MIDI ...]   (default: C4 E4 G4 C5 A5)"""
import sys, os, math, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from masking import spec, cents, SR
import synth

SLOT, RING, T_AMP = 0.75, 0.6, -5.0


def place(x, s, at):
    i = int(at * SR); x[i:i + s.shape[1]] += s[0][:len(x) - i]


def scored(x, hz, at, lo, hi):
    f, S = spec(x, 0.0, at + 0.01, at + 0.16)
    _, P = spec(x, 0.0, at - 0.16, at - 0.01)
    reg = (f >= lo) & (f <= hi)
    R = np.clip(S - P, 0, None)[reg]
    fr = f[reg]
    c = np.array([cents(v, hz) % 1200 for v in fr]); band = np.minimum(c, 1200 - c) <= 50
    pk = fr[np.argmax(R)]; cp = cents(pk, hz) % 1200
    hit = min(cp, 1200 - cp) <= 50
    amp = 10 * math.log10((R[band].sum() + 1e-20) / (P[reg].sum() + 1e-20))
    return hit and amp >= T_AMP, hit, round(amp, 1)


def main():
    midis = [int(m) for m in sys.argv[1:]] or [60, 64, 67, 72, 81]
    r = np.random.default_rng(0)
    ok = True
    for m in midis:
        hz = 440 * 2 ** ((m - 69) / 12); lo, hi = hz / 2 ** (3 / 12), hz * 2 ** (3 / 12)
        t1, t2 = 1.0, 1.0 + SLOT
        rep = np.zeros(int(4 * SR)); tie = np.zeros(int(4 * SR))
        n1 = int((SLOT + RING) * SR)
        place(rep, synth.lead(hz, n1, r), t1)
        n0 = int(round(t2 * SR)) - int(round(t1 * SR))       # as Radio._motif: offsets of the two placements
        place(rep, synth.lead(hz, n1, r, *synth.lead_continue(hz, n0, 0.0, 0.0)), t2)   # live repeat rule (#1091)
        place(tie, synth.lead(hz, int((2 * SLOT + RING) * SR), r), t1)
        a = [scored(rep, hz, t, lo, hi) for t in (t1, t2)]
        b = [scored(tie, hz, t, lo, hi) for t in (t1, t2)]
        n_rep, n_tie = sum(z[0] for z in a), sum(z[0] for z in b)
        good = n_rep == 2 and n_tie == 1 and b[0][0]
        ok &= good
        print("MIDI %d (%.1f Hz): repeat found %d of 2 (amp %s / %s dB), tie found %d of 1 (amp %s / %s dB) -> %s"
              % (m, hz, n_rep, a[0][2], a[1][2], n_tie, b[0][2], b[1][2], "PASS" if good else "FAIL"))
    print("ALL PASS" if ok else "SOME FAIL: do not interpret repeat rows")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
