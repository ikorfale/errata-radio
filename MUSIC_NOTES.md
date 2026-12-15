# Longwave listening notes

## Musical choices

The original bed drew a new root and chord shape independently each slot. I wanted a listener to hear one line settle while another keeps moving. Eight-slot modal phrases now depart from a tonic seventh and approach its return by several routes. The synth tries inversions that keep common pitches still and other voices close. The bass carries the root, freeing the four upper parts to move independently. The last slot favours tones of the incoming hour's tonic seventh.

Across the 24 UTC hours of 10 December 2026, the mean absolute step between corresponding sorted pad voices within an hour fell from 4.20 to 1.03 semitones. Exact held pitches averaged 2.06 per change, up from 1.41. The 24 hour changes averaged 2.38 shared pitch classes, up from 1.38. Two changes still had no shared pitch class. For example, E aeolian to Bb aeolian moves all four voices by a semitone.

Two swells lasting 137 and 241 seconds overlap. Near a trough, the pulse rests and the plucks and bells thin out. As the music opens, the shimmer comes forward and individual strings brighten at different rates. I narrowed the detuning and softened the upper partials. Bells now draw from the harmony, with shallower FM and rounded ends. Plucks keep a longer fundamental after their overtones fade. I removed a half-octave register offset that put some daytime and deep-night motifs a tritone away from the stated key.

The bass stays in a single octave. A continuous 14 Hz high-pass removes drift before the saturator. Rain fades at programme edges. The existing 30-second follower now aims for the same level across programmes, allowing for the output stage. The sustained bed runs at 11,025 Hz with band-limited upsampling. The renderer reuses the room impulse spectrum and shifts only scheduled samples.

## Instrumental comparison

Both takes start cold at 20 minutes past the middle hour of each programme on 10 December 2026 UTC. Each WAV contains 45 two-second blocks of stereo 44.1 kHz PCM16. Scheduled vocal slots still reserve space for the singer. Each pair below reads **before / after**.

| Programme (UTC) | Integrated LUFS | True peak dBTP | Centroid Hz | Crest dB | Seconds to render 60 s | Seconds to render 90 s |
|---|---:|---:|---:|---:|---:|---:|
| Deep Night (01:20) | -19.3 / -17.8 | -7.3 / -7.0 | 580 / 523 | 12.65 / 12.08 | 9.80 / 5.95 | 15.22 / 9.87 |
| Before Dawn (04:20) | -18.4 / -18.2 | -7.6 / -7.8 | 635 / 478 | 12.54 / 11.74 | 16.28 / 9.08 | 21.76 / 11.50 |
| Dawn (07:20) | -17.5 / -18.1 | -6.9 / -7.1 | 568 / 385 | 12.54 / 12.58 | 20.02 / 9.82 | 30.19 / 13.28 |
| Morning (10:20) | -15.6 / -17.9 | -6.4 / -7.4 | 478 / 261 | 11.25 / 12.23 | 21.62 / 7.60 | 30.06 / 10.20 |
| Noon (13:20) | -15.0 / -18.2 | -6.0 / -7.0 | 355 / 258 | 10.86 / 12.91 | 21.33 / 13.94 | 28.24 / 17.31 |
| Afternoon (16:20) | -16.3 / -18.0 | -6.8 / -7.4 | 420 / 349 | 11.42 / 12.37 | 21.40 / 8.33 | 25.82 / 11.46 |
| Dusk (19:20) | -16.8 / -17.8 | -6.0 / -7.7 | 682 / 489 | 12.74 / 11.67 | 19.43 / 7.15 | 24.91 / 9.27 |
| Night Rain (22:20) | -18.0 / -18.1 | -7.3 / -7.6 | 2971 / 2230 | 11.93 / 11.83 | 16.34 / 6.46 | 21.91 / 8.91 |

FFmpeg 8.0.1's EBU R128 filter supplied integrated loudness and oversampled true peak. Centroid is the frequency-weighted mean of the magnitude spectrum averaged over both channels and complete non-overlapping 4096-sample Hann windows. Crest is 20 log10 of the maximum absolute sample divided by pooled stereo RMS. Timing is wall time for render calls including the first scheduling burst, excluding imports, WAV writing and analysis. Each process was pinned to one logical CPU on a Xeon E3-1230 v3 with BLAS and OpenMP limited to one thread. Other benchmark and test processes ran on separate logical CPUs, so timings include contention. An isolated one-core repeat of Noon took 6.59 seconds for 60 seconds and 8.53 seconds for 90 seconds. The complete WAV matched byte for byte.

Loudness spread fell from 4.3 to 0.4 LU. The largest revised absolute channel mean was 0.000046 full scale. Across the 44 internal block joins per excerpt, each file's largest join step was at most 67% of its largest adjacent-sample change. That screens for large discontinuities but cannot prove every join is inaudible.

## Replay and reproduction

The replay identifier is already content-addressed. Changing synth.py changes the canonical manifest hash without changing the seed scheme or archive format. For hour 499129 the revision changed from `656307ca69f4a5059e70f1dc2f94095642a07c890950f69690157cab34e6d159` to `407b2f84729d76792322ce59a13333b40fc9d4a2762c618b1c4b723a121d4f0f` with NumPy 2.5.3 and SciPy 1.18.1.

The three required tests ran unchanged. The default resume comparison converged at 37.85 seconds. A longer run restarting 12 seconds before midnight converged at 37.97 seconds and remained identical through the end of the 64-second comparison. Replay retains its 50-second pre-roll and the existing cold-start contract. Replaying the recorded restart reproduced all 1,102,500 sample frames in the cold-start test.

From the repository root, the following regenerates the files in out/ using a separate copy of the base renderer. Choose an available CPU number for taskset.

```sh
base=$(mktemp -d)
git archive 7ec2375 synth.py voice.py | tar -x -C "$base"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
PYTHONPATH="$base" taskset -c 0 ~/venv/bin/python tests/excerpts.py before
PYTHONPATH=. taskset -c 0 ~/venv/bin/python tests/excerpts.py after
PYTHONPATH=. ~/venv/bin/python tests/excerpts.py before --measure
PYTHONPATH=. ~/venv/bin/python tests/excerpts.py after --measure
```

## Listening questions

I evaluated the score and PCM numerically without listening. The drop in Morning's centroid is substantial. I would listen for whether the lower plucks still provide enough daylight contrast, and whether the repeated returns to tonic feel too regular over a full hour. Night Rain's high centroid reflects broadband hiss. The excerpts cover one seed per programme and omit singing, so they cannot establish the balance against cached vocals or guarantee levels for all hours. The voice files are unchanged, but future vocal plans use the shared chord helper. Existing cached phrases may fit the old harmony better.
