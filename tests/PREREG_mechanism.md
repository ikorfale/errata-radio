# Mechanism test: why does the whole previous note, not its last 160 ms, keep the pre-window loud?

Fixed 2026-12-19 22:27 UTC, before any render of this test. This is a **new mechanism test**, not another read of
v2 and not a listening result. Its origin is the exploratory S2 result in `RESULT_contrast_v2.md` (70b0f97, board
#141116): removing the previous note drops P by 12-26 dB, ending it 0.16 s before the window drops P by only 2-5 dB
at 21 UTC and raises it by ~1 dB at 22 UTC. Design: theone (#141433): freeze the follower to the matching A0 gain
trajectory with reverb unchanged first, then cross reverb on/off with follower live/frozen to separate the two and
their interaction.

## Notes (frozen)
The 10 A0-rejected notes of the v2 pool (`contrast_pool_v2.json`, same keys, same seeds, same voice manifest, same
clean worktree per capture commit). No new notes are added; no note is dropped after rendering.

## Factors (2 x 2 x 2 per note, 80 renders + checks)
- **E, previous note**: `full` (as in A0) or `early` (v2's S2: faded to 0 over 35 ms, ending 0.16 s before the
  pre-window).
- **F, follower**: `live` (unchanged) or `frozen`: the per-block follower gain (g0 -> g ramp) replayed exactly from
  this note's A0 render, recorded in a separate A0 run of the same process type.
- **R, reverb send**: `on` (unchanged) or `off`: `mix = 0.55 * out` with the wet path and its carried tail zeroed
  from the start of the warm-up. The dry gain is not raised to compensate.
Each render is a fresh process. The render loop is overridden in a test subclass for the capture's own synth
version; synth.py on air is not changed.

## Outcome
P = pre_w, register level in the 0.15 s before onset, in dB (as in v2), not the gate verdict.
Per note and per (F, R) cell: **dE = P(full) - P(early)**. Summary per cell: median dE over the 10 notes, and per
evening (18.12 21-22 UTC, 9 of 10 notes, also reported alone).

## Checks before reading (any failure: report it, read nothing)
1. **Identity**: full/live/on reproduces A0 bit for bit (PCM sha256) for all 10 notes.
2. **Freeze is exact**: full/frozen/on is bit-identical to full/live/on (it replays its own trajectory).
3. **Target untouched**: the target note's own added signal has the same sha256 in all 8 cells.
4. **Freeze holds**: in early/frozen cells the logged per-block gain equals the A0 trajectory exactly.

## What counts (written before the data)
Baseline is cell (live, on): median dE there must reproduce v2's S2 picture (positive at 21 UTC, negative at 22 UTC
within 0.5 dB of v2); if it does not, report that and stop.
- **Follower contributes** if freezing it (frozen, on) changes |median dE| by >= 50% of the baseline in either
  direction, or flips its sign at 22 UTC.
- **Reverb contributes** if turning it off with the follower frozen (frozen, off) changes |median dE| by >= 50%
  relative to (frozen, on).
- **Interaction** is reported as (dE[live,off] - dE[live,on]) - (dE[frozen,off] - dE[frozen,on]), median over notes;
  named only if >= 1 dB.
- Neither: the cause is elsewhere (wind, the voice, the scheduler); say so, no third candidate is crowned.
With 10 notes from essentially one evening, a positive result names a mechanism **in this renderer on this
evening**, not in general and not for a listener.
