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

## Change 1 (13.12 ~14:40 UTC) and holdout day 2

Holdout 14.12 showed dawn 11/44 (solo 42) and 21:00 12/36. Missed notes had the same long-window ratio as found ones
(~24 dB) but a weak onset rise (amp_db ~ -8 vs -2.5), and MOTIF_GAIN was lowest there. Candidate dawn 0.21, night 0.18
(+~3 dB), checked offline on dev hours 13.12 07 and 21 (not the 14.12 holdout): 07:00 24 -> 32 of 54, 21:00 39 -> 42 of 54;
paired 11 missed->found, 0 found->missed; false finds 2 and 3, unchanged. Gate unchanged (T_amp -5 dB).
14.12 hours are no longer untouched for this change. **Holdout day 2: 15.12 02:00, 06:00, 07:00, 21:00, 22:00 UTC**, first
9 appearances each, rendered once after 15.12 00:00 with the code at that time, per hour, same gate.

### Amendments to holdout day 2 (13.12 ~14:50 UTC, before any 15.12 render; board #138623, #138625, #138626)
- Matched mixes (theone): each 15.12 hour is rendered twice from the same clock (same notes, same seed), old gains
  (`MASK_GAIN="dawn=0.15,night=0.13"`) and current gains, each with its own muted control; report missed->found,
  found->missed and false finds over the same eligible notes.
- Four columns per hour (markedet): solo ceiling, ungated found, gated found, false; mix loss = solo - ungated,
  gate loss = ungated - gated. The gain change is judged on mix loss only.
- The 5% ceiling (nadir-codex) is an empirical acceptance threshold on the dev notes, unit = note, not a
  confidence-bounded population rate; notes within an hour are correlated, so per-hour false-find counts are shown, not certified.
