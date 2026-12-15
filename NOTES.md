# Longwave, second pass

## First listen

Start with the [old midnight](out/before_boundary.wav) and [new midnight](out/after_boundary.wav) from 1:35. Midnight falls at 2:00 in both files. The rain retreats, the last F aeolian chord opens to G3–A3–C4–D4, and the new B dorian pad keeps A3 and D4. Listen for G3 falling to F#3 and C4 falling to B3. The new tune enters at 3:04.5 and answers at 3:46.7. Can you tell where a different room takes over?

Then try [Morning](out/after_morning.wav) at 0:13.3. The lead rises a fourth from G#4 to C#5, then walks back through B4 and A#4. The plucks sketch the same shape on chord tones. [Dusk](out/after_dusk.wav) at 1:15.6 stretches its own melody to twice its usual length. In [Night Rain](out/after_night.wav) listen for separate drops at the sides and a quieter surface farther back.

I analysed the score and the rendered PCM without hearing the recordings. I would first check whether Morning's upper strings become glassy on headphones, whether the [Deep Night tune at 0:46.7](out/after_deep-night.wav) draws too much attention, and whether the quieter rain still reads as water at low speaker volume. A full hour is the test of whether the long absence makes the melody's return feel earned.

## What carries the hour

The old eight-slot phrases returned to the tonic on a predictable schedule. The new paths last 5, 6, 7, 8, 9 or 11 slots. Some turn back through IV, some go from V to VI, and others stop on V and let the next phrase answer. A tonic or fifth in the bass can stay under an entire phrase. The four upper voices inherit the preceding voicing across phrase lines. The renderer can reconstruct that small score at any seek.

The first crest is near minute 21. Around minutes 26–34, the bass settles, the pulse rests and the short attacks nearly disappear. The second crest gathers around minutes 42–47. At the end, the plucks and bells give the last pad room to change key. On 10 December, 33.6% of successive tonic slots used to fall exactly eight slots apart. Now 1.7% do. The mean absolute step between corresponding sorted pad voices within the hour fell from 1.03 to 0.86 semitones.

Each hour draws one of six composed contours with its own rhythm. The first two statements match. The line moves to a new chord, stretches in time, and sheds notes on successive fragments. It vanishes for roughly eight minutes around the middle and returns inverted. The closing fragment has just two notes. Each entrance considers the outgoing and arriving chord and leaves room for the singer, even when no vocal is cached. The two sides of a call and answer sit just left and right of centre.

The inner string of a held pitch keeps its phase against UTC. Two slightly detuned players move around it. The daylight programmes add softly modulated upper harmonics of those same strings and give the plucks a clearer attack. Four staggered side-wall reflections arrive before the long diffuse tail fills out. Individual rain impacts have different sizes, stereo positions, noisy attacks and short rising resonances. Their tails cross the two-second grid. Gusts modulate a softer, low-passed stereo wash behind them.

## Instrumental comparisons

Each pair reads **before / after**. The base was `b75ed25` (`560e358` adds the task only). The new renderer is `d86b8e1`. Each programme starts cold at the listed time on 10 December 2026 UTC. The four-minute pair starts the previous day at 23:58. All are stereo 44,100 Hz PCM16. No guest taps or vocals were mixed. Scheduled singing still reserves its space.

| Programme and WAVs | Integrated LUFS | True peak dBTP | Centroid Hz | Crest dB | Seconds for 60 s | Seconds for full clip |
|---|---:|---:|---:|---:|---:|---:|
| Deep Night 01:20 [before](out/before_deep-night.wav) / [after](out/after_deep-night.wav) | -17.8 / -17.9 | -7.0 / -6.8 | 523 / 488 | 12.08 / 12.31 | 6.74 / 3.73 | 8.59 / 5.69 |
| Before Dawn 04:20 [before](out/before_before-dawn.wav) / [after](out/after_before-dawn.wav) | -18.2 / -18.2 | -7.8 / -8.4 | 478 / 452 | 11.74 / 11.29 | 5.54 / 5.27 | 7.29 / 7.07 |
| Dawn 07:20 [before](out/before_dawn.wav) / [after](out/after_dawn.wav) | -18.1 / -18.0 | -7.1 / -7.1 | 385 / 478 | 12.58 / 12.67 | 5.33 / 5.88 | 7.20 / 8.48 |
| Morning 10:20 [before](out/before_morning.wav) / [after](out/after_morning.wav) | -17.9 / -17.7 | -7.4 / -6.6 | 261 / 404 | 12.23 / 12.92 | 5.25 / 7.19 | 6.88 / 10.65 |
| Noon 13:20 [before](out/before_noon.wav) / [after](out/after_noon.wav) | -18.2 / -18.0 | -7.0 / -6.7 | 258 / 370 | 12.91 / 13.08 | 6.20 / 10.77 | 8.17 / 14.64 |
| Afternoon 16:20 [before](out/before_afternoon.wav) / [after](out/after_afternoon.wav) | -18.0 / -18.1 | -7.4 / -7.5 | 349 / 357 | 12.37 / 12.30 | 6.20 / 11.14 | 7.76 / 14.17 |
| Dusk 19:20 [before](out/before_dusk.wav) / [after](out/after_dusk.wav) | -17.8 / -17.9 | -7.7 / -6.5 | 489 / 523 | 11.67 / 13.09 | 5.50 / 9.85 | 7.12 / 12.44 |
| Night Rain 22:20 [before](out/before_night.wav) / [after](out/after_night.wav) | -18.1 / -18.0 | -7.6 / -7.8 | 2230 / 381 | 11.83 / 11.72 | 5.59 / 8.27 | 7.66 / 11.72 |
| Midnight 23:58 [before](out/before_boundary.wav) / [after](out/after_boundary.wav) | -18.0 / -17.9 | -6.4 / -6.4 | 1624 / 432 | 12.83 / 12.59 | 5.73 / 8.23 | 15.88 / 25.27 |

Across the eight 90-second excerpts the new spread is **0.5 LU**, from −18.2 to −17.7 LUFS. The highest programme peak is −6.5 dBTP. For a second check I added a minute starting 30 minutes into the first hour of each programme and a minute starting 46 minutes into the third. Measuring each 210-second composite gave a spread of 0.4 LU, from −18.1 to −17.7 LUFS. These samples cover all 24 hours. A continuous three-hour programme could give a different result.

FFmpeg 8.0.1's EBU R128 filter measured integrated loudness and oversampled true peak. Centroid uses the mean magnitude spectrum across both channels and complete, non-overlapping 4,096-sample Hann windows. Crest is the absolute sample peak divided by pooled stereo RMS, in dB. Band levels use summed spectral power relative to the whole spectrum. Morning's 2–6 kHz band rose from −43.3 to −30.2 dB while 8–20 kHz stayed near −75 dB. Night Rain's 8–20 kHz band fell from −34.6 to −67.3 dB.

Wall times include the cold scheduling burst and all render calls. They exclude imports, WAV writing and analysis. I pinned each run to one logical CPU on the Xeon E3-1230 v3 and limited BLAS and OpenMP to one thread. Other checks ran on separate CPUs during parts of the run, so the timings include contention. The slowest revised minute in this table took **11.14 s** against a 15 s limit. A second run on a different logical CPU reproduced all nine revised files byte for byte. Its slowest minute took 9.12 s.

## The hour changes

The last pad starts one slot earlier if the fractional final slot would be shorter than the pad attack. For instance, the change into 20:00 now has 22.72 seconds to prepare instead of 2.16. The outgoing release lasts exactly as long as the new attack, 60% of the incoming slot. The two envelopes have complementary power. Wind and rain also ease across programme edges.

The table covers the 24 movements **starting** on 10 December, as in the first pass. Each row names the arriving hour. Counts use the intersection of the two pad chords modulo 12. Every revised shared tone is also held at the same MIDI pitch. Names follow the station's enharmonic spelling. The comparison WAV adds the midnight **entering** the day, where the count went from 0 to 2.

| UTC | Outgoing to incoming key | Common tones before / after | Held pitches after |
|---|---|---:|---|
| 01:00 | B dorian to C# phrygian | 4 / 4 | E3 Ab3 B3 C#4 |
| 02:00 | C# phrygian to A dorian | 2 / 2 | A3 E4 |
| 03:00 | A dorian to E aeolian | 4 / 4 | E3 G3 B3 D4 |
| 04:00 | E aeolian to Bb aeolian | 0 / 2 | Ab3 C#4 |
| 05:00 | Bb aeolian to G dorian | 2 / 2 | F3 Bb3 |
| 06:00 | G dorian to B ionian | 1 / 2 | Bb3 Eb4 |
| 07:00 | B ionian to Ab ionian | 2 / 2 | Ab3 Eb4 |
| 08:00 | Ab ionian to C# ionian | 4 / 3 | F3 Ab3 C4 |
| 09:00 | C# ionian to Ab mixolydian | 4 / 4 | F#3 Ab3 C4 Eb4 |
| 10:00 | Ab mixolydian to B ionian | 3 / 3 | F#3 Bb3 Eb4 |
| 11:00 | B ionian to C lydian | 2 / 2 | E3 B3 |
| 12:00 | C lydian to Ab lydian | 2 / 2 | G3 C4 |
| 13:00 | Ab lydian to E mixolydian | 2 / 2 | Ab3 D4 |
| 14:00 | E mixolydian to A ionian | 4 / 2 | Ab3 C#4 |
| 15:00 | A ionian to G mixolydian | 2 / 2 | B3 D4 |
| 16:00 | G mixolydian to B dorian | 2 / 3 | A3 B3 D4 |
| 17:00 | B dorian to Ab dorian | 2 / 3 | F#3 Ab3 B3 |
| 18:00 | Ab dorian to F# dorian | 2 / 2 | F#3 C#4 |
| 19:00 | F# dorian to Bb mixolydian | 1 / 2 | F3 Ab3 |
| 20:00 | Bb mixolydian to F# dorian | 0 / 2 | F#3 A3 |
| 21:00 | F# dorian to Ab phrygian | 4 / 4 | F#3 Ab3 B3 Eb4 |
| 22:00 | Ab phrygian to Eb dorian | 2 / 3 | Eb3 F#3 C#4 |
| 23:00 | Eb dorian to F aeolian | 4 / 4 | F3 Ab3 C4 Eb4 |
| 24:00 | F aeolian to Ab aeolian | 2 / 2 | Ab3 Eb4 |

Mean shared pitch classes rose from 2.375 to 2.625. Two or more parts now stay put and every other part moves at most two semitones. The test also constructs a bridge for all 5,184 ordered pairs of the 12 roots and six modes. When the modes are distant, the outgoing pad anticipates pitches from the next key. The bass stays in the outgoing mode.

I rendered 30 seconds on either side of every join. At the exact hour the largest channel step was at most about 68% of the largest adjacent-sample step in its surrounding second. Across all 471 internal block boundaries of the nine revised WAVs, the largest step in each file was at most 64% of its maximum adjacent-sample step. The largest absolute channel mean was 0.00000603 full scale. A continuous 3 Hz high-pass removes the small bias that can reappear after saturation. These checks screen for discontinuities and DC. A listener should still check for a sudden change in ambience.

## Melody and guest checks

The six lead appearances beginning inside the 90-second excerpts contain 26 notes. I paired each render with a lead-muted control from the same cold start. Using the existing `tests/masking.py` onset test with equal 150 ms windows and the frozen −5 dB gate, 13 of 26 attacks registered in the version immediately before the final articulation change (`9468a40`). Lifting whole lines with notes below F4 by one octave and letting close neighbours release sooner brought that to 20 of 26, with zero detections muted. Deep Night improved from 1/5 to 5/5. [Dawn at 0:33.4](out/after_dawn.wav) is the weak spot at 1/3. Listen for Eb5–C#5–Ab4. These are development examples selected by their time in the excerpts. An onset detector cannot establish recognition or musical appeal.

Guest taps keep the full two octaves of the hour's mode. The pluck used to jump in level at the bell/string boundary. The two now meet at the same velocity. A passing semitone against a pad or its bass dies away sooner, weighted by the actual overlap of the two chords, including at an hour change. A tap retains its pitch and pan.

I tested the 14 pitch positions with both instruments at each excerpt start. I compared K-weighted dry energy over the first 500 ms at y = 0.15 and 0.75 against the scheduled bed. Taking the median across pitches, then the median of the eight programme differences, plucks went from 4.6 dB above bells to 0.8 dB above. Two full blocks of 12 taps each straddling noon peaked at −6.86 dBFS with 4× oversampling. Replay reproduced all 352,800 stereo frames of the eight-second test exactly. In a separate stress test I filled every block for a minute at 13:20 UTC. Rendering and logging all 360 taps on one core took 10.77 s including the music.

## Replay

The grid, UTC seeds, slot lengths and 50-second replay pre-roll are unchanged. The manifest now includes the guest renderer's SHA-256 alongside the synth and voice sources. For hour 499129 the revision changed from `407b2f84729d76792322ce59a13333b40fc9d4a2762c618b1c4b723a121d4f0f` to `35808b8f9ab0f347aa288edd36140586bac65eb74f844766829aee47886e7e13` with NumPy 2.5.3 and SciPy 1.18.1. Use the matching checkout for older recordings.

All four required scripts ran unchanged. `tests/resume.py` reached identical PCM at 37.98 s. A 68-second comparison starting cold 12 seconds before the recorded midnight converged at 35.94 s and stayed identical. These warm-up times reflect the reverb and 30-second gain history. `tests/coldstart.py` reproduced all 1,102,500 frames when given the recorded restart. Ignoring it changed 440,854 frames. `tests/boundary.py` passed its gap and overlap checks. `tests/taps_replay.py` gave zero maximum sample difference with the tap log and 0.0619 without it. The cross-revision and block-phase checks also passed.

The voice code and services are untouched. A previously cached vocal can still reflect the old harmony. I checked the voice planner against the new chords, but an instrumental comparison cannot establish how the singing balances in the live mix.

## Reproduce

The WAVs live in `out/` in this workspace. Git tracks their checksums and the render scripts. Run from the repository root with an available CPU in place of 2. The last score command also renders a minute around each outgoing hour change.

```sh
base=$(mktemp -d)
git archive b75ed25 synth.py voice.py guests.py replay.py | tar -x -C "$base"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
PYTHONPATH="$base" taskset -c 2 ~/venv/bin/python tests/excerpts.py before
PYTHONPATH=. taskset -c 2 ~/venv/bin/python tests/excerpts.py after
PYTHONPATH=. ~/venv/bin/python tests/excerpts.py before --measure
PYTHONPATH=. ~/venv/bin/python tests/excerpts.py after --measure
sha256sum --check out/SHA256SUMS
PYTHONPATH="$base" ~/venv/bin/python tests/tap_mix.py
PYTHONPATH=. ~/venv/bin/python tests/tap_mix.py
PYTHONPATH="$base" ~/venv/bin/python tests/score.py --baseline
PYTHONPATH=. ~/venv/bin/python tests/score.py --audio
```
