# Mechanism test of the pre-window level

[Frozen protocol](PREREG_mechanism.md) · [Render rows](out/mechanism_rows.jsonl)

All 10 notes rejected in the [v2 A0 rows](out/contrast_rows_v2.jsonl) were retained.
Each had one A0 recording and eight experimental renders, for 90 fresh processes.
Each used a clean checkout of its capture commit and the [frozen voice](v2_voice_frozen.json).
The 17.12 06 UTC voice was reconstructed and frozen in v2.

P is v2’s `pre_w` from 160 to 10 ms before onset. The protocol describes the S2 endpoint
as “before the pre-window”. This run used the specified [v2 S2 code](contrast_run_v2.py),
whose 35 ms fade ends 160 ms before onset, at the start of that window.
With reverb off, the mix was `0.55 * out` from the start of warm-up.

## Checks before reading

1. **PASS (10/10)** Identity. Full/live/on PCM SHA-256 matches both v2 A0 and the separate A0 recording.
2. **PASS (10/10)** Freeze is exact. Full/frozen/on and full/live/on have identical PCM SHA-256.
3. **PASS (10/10)** Target untouched. The target signal added to the mix has the same SHA-256 in all eight cells.
4. **PASS (10/10)** Freeze holds. Both early/frozen runs match every A0 gain pair, including block count.

## Baseline against v2

Both hourly medians must have the specified sign and be within 0.50 dB of v2.

| 18.12 UTC | Notes | v2 A0 − S2 (dB) | Live/on dE (dB) | Check |
|---|---:|---:|---:|---|
| 21 | 4 | +3.740 | +3.740 | PASS |
| 22 | 5 | -1.120 | -1.120 | PASS |

## Previous-note effect

dE = P(full) − P(early) in dB. Positive values mean the full note raised the pre-window level.
Columns give follower/reverb settings. The v2 indices `k` and `j` start at zero.

| UTC (2026) | Hour ID | k | j | Live/on | Live/off | Frozen/on | Frozen/off |
|---|---:|---:|---:|---:|---:|---:|---:|
| 17.12 06 | 499302 | 6 | 4 | +2.60 | +2.77 | +2.60 | +2.75 |
| 18.12 21 | 499341 | 1 | 1 | +3.27 | +11.11 | +3.27 | +11.08 |
| 18.12 21 | 499341 | 3 | 1 | +2.39 | +5.82 | +2.40 | +5.82 |
| 18.12 21 | 499341 | 4 | 1 | +4.21 | +11.50 | +4.21 | +11.49 |
| 18.12 21 | 499341 | 6 | 1 | +5.35 | +12.04 | +5.35 | +12.05 |
| 18.12 22 | 499342 | 0 | 1 | -0.94 | +15.25 | -0.94 | +15.25 |
| 18.12 22 | 499342 | 1 | 1 | -1.17 | +14.97 | -1.17 | +15.29 |
| 18.12 22 | 499342 | 3 | 1 | -1.23 | +15.48 | -1.23 | +15.89 |
| 18.12 22 | 499342 | 4 | 1 | -0.94 | +15.04 | -0.94 | +15.29 |
| 18.12 22 | 499342 | 5 | 1 | -1.12 | +11.62 | -1.12 | +11.74 |
| **Median, All 10 notes** | | | | **+0.725** | **+11.830** | **+0.730** | **+11.895** |
| **Median, 18.12 21–22 UTC only (9)** | | | | **-0.940** | **+12.040** | **-0.940** | **+12.050** |

## Preregistered verdicts

These verdicts apply only **in this renderer on this evening**.

The percentages show how much the magnitude of median dE changed. The follower comparison
uses frozen/on relative to live/on. The reverb comparison uses frozen/off relative to frozen/on.
A change of at least 50% in either direction qualifies.

At 22 UTC with reverb on, median dE was -1.120 dB with the follower live and
-1.120 dB with it frozen. There was no sign flip.

The last column is the median of the per-note contrast `(live/off − live/on) − (frozen/off − frozen/on)`. The preregistered cutoff is ≥ 1 dB.

| Sample | Freeze | Follower contributes | Reverb off | Reverb contributes | Median contrast (dB) |
|---|---:|---|---:|---|---:|
| All 10 notes | +0.7% | No | +1529.5% | Yes | -0.005 (below cutoff) |
| 18.12 21–22 UTC only (9) | +0.0% | No | +1181.9% | Yes | -0.010 (below cutoff) |
