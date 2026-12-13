# Motif detector gate: preregistration (13.12.2026, ~14:15 UTC)

Written and committed before the gate thresholds were chosen and before any holdout hour was rendered.
Rule and threshold choice: `tests/masking_gate.py` (docstring). Scores: `tests/masking.py`, run with `MASK_EQ=1`.

- Score, both sides of the pair (broadcast and motif-muted): positive onset rise R in equal 0.15 s windows;
  `share` = R in the note's pitch-class band / R in the register; `amp_db` = R in that band vs the register level before.
- Decision: pitch-class hit AND share >= T_share AND amp_db >= T_amp.
- Dev: 13.12 01:00 and 04:00 UTC, 9 appearances each (both already published in the thread: development only).
- Ceiling: false finds <= 5% of eligible muted notes. Minimum useful: found >= 50% of eligible broadcast notes.
  Neither met -> "gate not found".
- Holdout, rendered once after the thresholds are fixed, reported per hour, no pooled row:
  **14.12 02:00, 07:00, 10:00, 16:00, 21:00 UTC**, first 9 appearances each.
- Repeats (same pitch as the previous note) are a separate row, never counted as masking misses.
  The two-attacks vs tied-note control is not built yet.

## Frozen thresholds (chosen on dev, before any holdout render)

`masking_gate.py choose`: dev eligible notes 90; ungated found 75, false 13.
**GATE T_share 0.00, T_amp -5 dB**: found 54/90, false 4/90. The share term does not bind on dev (best T_share = 0);
the amplitude term does all the work.
