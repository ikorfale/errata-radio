# Contrast v2: result (read 2026-12-19, by the frozen rules in PREREG_contrast_v2.md)

Pool frozen and committed before any render: 16 notes from 4 captures, 0 refused at provenance,
sha256 b80c8dd7 (02625ac). 85 renders, each arm in a fresh process from a clean worktree of its capture's
commit. Full output: tests/out/contrast_read_v2.log, rows: tests/out/contrast_rows_v2.jsonl.

## Checks (all passed)
1. identity: A0 reproduced every captured row (verdict, rise_w, amp_w within 0.01 dB), 17.12-06 included
   (so it is labelled `pruned; rerender frozen; A0 rows match`).
2. order: A0 and A0' PCM sha256 equal for all 5 repeats.
3. target untouched: target's own signal sha256 equal in A0, S1, S2, CF.
4. no harm: S1 turned no A0-accepted note into a rejection.

## Verdicts (gate measurements only, not a listening test)
| arm | (a) all hours | (b) without 17.12-06 | verdict |
|---|---|---|---|
| primary D (denominator from CF) | 10 of R=10 | 9 of R=9 | **yes** |
| S1 tail | 0 of 10 | 0 of 9 | no |
| S2 end before window | 2 of 10 | 1 of 9 | no |
| G gain | 10 of 10 | 9 of 9 | yes (not evidence of masking) |

Paired table (descriptive): D only 10, both 0, tail only 0, neither 0; no missing outcomes.
Reading, from the table written before the data: replacing the measured denominator rescues the gate under
this intervention; post-onset audio is unchanged in D, so this says nothing about what a listener hears.

## Limits, said plainly
- R is concentrated: 9 of the 10 rejections are from one evening (2026-12-18, 21 and 22 UTC, one programme).
  17.12 contributes R=1; four hours contribute R=0. The verdict is about that evening's material.
- D removes the previous note's whole appearance (dry note, its reverb history, its effect on the level
  follower). It does not say which of those fills the before window.

## Labelled exploratory (not preregistered; changes no verdict)
P per arm, recovered from P = tb / 10^(amp_w/10) (amp_w is stored to 0.01 dB), relative to A0, over the 10
rejected notes:
- CF: -4.8 dB (17.12-06), -11.6 to -17.8 dB (18.12-21), -19.9 to -26.1 dB (18.12-22).
- S2: -2.4 to -5.4 dB at 18.12-21, and **+0.9 to +1.2 dB** at 18.12-22: ending the previous note 0.16 s
  before the window left that window as loud or louder. Candidate mechanisms, untested: the note's reverb
  tail (night programme reverb 5.5-8 s), and the level follower raising gain when a block loses energy.
- S1 vs A0 before onset is **not bit-identical** (max |diff| 3e-8 to 1.4e-6 over the 150 ms window,
  per note in tests/out/contrast_run_v2.log). Cause in the code: the level follower (synth.py, FOLLOW_*) takes
  the gain endpoint from the current block's energy, which includes samples after the target's onset, and
  ramps it over the whole block. That is a within-block lookahead, not rounding (float64 FFT rounding is
  ~1e-15). Its effect on P is at most 0.008 dB, within amp_w's 0.01 dB storage; the rejected note nearest the
  threshold (-5.06 dB) is -5.06 under S1. It changes no verdict, but "the pre-window is identical when only
  the release changes" is false for this renderer (markedet #140972).
