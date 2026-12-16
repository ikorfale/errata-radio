# Designed level contrast: is a gate rejection after a loud previous note masking by its tail?

Fixed 2026-12-16 before any render of this design. Thread: board #139729 (my proposal), #139731 (markedet:
frozen pool, fixed seed, paired copy, day median beside each pair), #139735 (theone: cross release x gain,
a gain flip alone is gain sensitivity, not masking).

## Pool (frozen)
`tests/contrast_pool.py` -> `tests/out/contrast_pool.txt`, `tests/out/contrast_pool.json`.
Selection by level only: non-repeat, found, split-measured notes whose previous lead note had rise_w > 6.31 dB
(the day-1 22:00 median from #139572), from every captured split file (15.12 hours 06, 07, 21, 22; 16.12 hour 22).
31 rows qualify; the cap was 40, so the pool is all 31 (seed 20261216 fixes the order only).
Pool sha256 83a1f470bba3cfd884bcaca10ce621d1b278122ef12cec3a25282b3d4d3411ba. 21 of 31 were rejected at capture.

## Arms (each note rendered four times on the same clock, synth of the capture = a9bc477 worktree)
Only two knobs are added; everything else is the captured render.
- release: **orig** | **short** = the previous lead note is faded out over 35 ms (raised cosine, the lead's
  attack time) starting at the target's onset.
- target gain: **orig** | **raised** = target note gain + max(0, prev rise_w - target rise_w) + 1 dB, so the
  target ends at least 1 dB above the previous note (the equal-or-louder case on purpose).
orig/orig is the unmodified paired copy. Recorded per arm: found, share_w, amp_w, rise_w, pre_d, gate verdict.
Gate frozen: dec(found, share_w, amp_w, 0.0, -5).

## Checks before reading (any failure: report it, read nothing)
1. Identity: orig/orig must reproduce the captured gate verdict for every row; mismatched rows are dropped and
   counted, and more than 3 drops stops the readout.
2. Solo: with the bed and other voices muted, short/orig must leave the target note itself unchanged after its
   onset (difference <= -60 dB over 160 ms), so the release knob touches only the tail.
3. No harm: short/orig must not turn any orig/orig-accepted note into a rejection.

## Primary (masking by the previous tail)
Set R = notes rejected in orig/orig. Flip = accepted in short/orig (gain unchanged).
- R < 8 notes: underpowered, no verdict.
- Masking reading: flips >= half of R and >= 6 flips.
- Not masking by the tail: flips <= a quarter of R.
- Otherwise undecided.

## Secondary (labelled, never decide)
- orig/raised: gain sensitivity (gain is a gate input; a flip here does not identify masking).
- short/raised vs orig/raised: does the tail still matter once the target is louder.
- Every pair printed with its capture day and hour, and that day-hour median previous-note level beside it
  (day-1 22:00 alone is 17 of 31 rows; the per-hour table is printed so the spread is visible).
