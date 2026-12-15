# Longwave · the outer coast

The light and its path across the sea are the two moving focal points. A low saddle in the distant hills leaves open water between them. The headland is deliberately angular against the softer sky. I drew the tower, gallery rails, cottages, trees and fractured rock in Pillow at triple size, then downsampled the artwork. No image files are needed to run the scene.

## Rendering

- `painting.py` builds repeatable noise, stars, coast and type. The Noto Serif italic movement title follows the channel banner. Small text sits over localized shading. The invitation arrow is drawn as a line so it survives fonts with incomplete symbol coverage.
- `sea.frag` blends eight UTC palettes over the last hour of each three-hour slot. Two drifting scales of fractal noise form the cloud banks. The night sky adds a star field, a faint band of light, aurora in Deep Night and diagonal rain in Night Rain. The moon uses a mean synodic month from the January 2000 new moon. The sun and moon follow composed paths for this fictional coast. Their positions are illustrative.
- Wave texture coordinates compress toward the horizon. A slow swell displaces two moving ripple fields. Mip filtering reduces distant shimmer. Slope drives sky reflections, broken highlights, foam and the lantern reflection. Up to 40 recent listener notes rise in brightness and decay over ten seconds as paired elliptical waves.
- `finish.frag` combines the 800 × 450 floating-point atmosphere and sea with full-output-resolution coast, light cone, halo, highlight roll-off, stationary dither and captions. The slow camera moves by at most three design pixels horizontally and 1.5 vertically. The animation clock wraps after 10,000 seconds to preserve float precision. The texture speeds and angular frequencies are chosen to meet at the wrap.
- `scene.py` smooths the live brightness value with a roughly 3.3-second time constant. This modulates the lamp, glitter and aurora. No separate audio decoder runs in the renderer. The original background radio poller keeps the latest successful data on network errors. The original renderer is in `scene_classic.py` for EGL failure and the existing brand artwork script.
- `stream.sh` opens the MP3 input first with shorter probing, maps the streams explicitly and uses two x264 threads. Opening video first had stalled the raw pipe while FFmpeg probed the live audio. For a hard four-logical-CPU limit on the entire pipeline, launch it under `taskset -c 0-3`. The renderer sets three llvmpipe workers plus the calling thread.

## Reproduction

Run from this directory with the supplied Python environment. The preview and temporal tests are offline. The clips need the radio at RADIO_URL, including its live MP3 endpoint.

```sh
python3 preview.py
python3 temporal.py
TV_SECONDS=120 taskset -c 0-3 python3 scene.py > /dev/null
```

The stills use the supplied sample metadata, with daypart labels from the displayed UTC hour. The first four rows of the contact sheet follow UTC order from 01:00 through 22:00, then the last row compares the new and full moon at 01:00. Run the following with fresh output paths. These shifts apply to the recording hour of 08 UTC. The music, key, chord and player count remain live when previewing a different sky.

```sh
TV_SECONDS=30 TV_SHIFT_H=-1 taskset -c 0-3 ./stream.sh out/dawn.mp4
TV_SECONDS=30 TV_SHIFT_H=14 taskset -c 0-3 ./stream.sh out/night.mp4
TV_SECONDS=30 TV_SHIFT_H=17 TV_FAKE_TAPS=1 taskset -c 0-3 ./stream.sh out/taps.mp4
```

The synthetic demonstration places 20 visual notes 1.22 seconds apart. It sends nothing to the radio and leaves the live audio and player count unchanged.

## Encoded previews

All three runs pinned both FFmpeg and Python to CPUs 0–3. FFprobe reported 720 H.264 frames at 1280 × 720 and a 44.1 kHz AAC track, each stream exactly 30.000 s. I checked decoded frames at 12 s and measured audio level with FFmpeg volumedetect.

| Clip | Unique renders | Repeated slots | Mean audio level |
| --- | ---: | ---: | ---: |
| Dawn | 720 | 0 | −19.7 dB |
| Night Rain | 720 | 0 | −20.1 dB |
| Deep Night with taps | 719 | 1 | −20.3 dB |

In early tests I tried running the encode and a second renderer on separate logical CPU sets. This host maps CPUs 4–7 to the same physical cores as 0–3. Competing renders caused heavy frame loss. I discarded those clips and ran the recordings and sustained benchmark sequentially. The final pipeline also moves the caption shading into the lower-resolution pass, leaving more time for encoding.

## Sustained performance and continuity

The 120-second command above produced **2,880 frames in 120.000 seconds, 24.000 rendered fps, 0 repeats (0%)** on Mesa llvmpipe at 1280 × 720. Timing starts after texture construction and a warm-up render. The renderer uses a monotonic deadline per frame, reusing the previous output when more than two slots behind. The test ran during the live Dawn slot. See `out/benchmark.log`.

For each sequence below, `temporal.py` fixes the camera and radio metadata, advances the animated scene by 1/24 s and measures the mean absolute difference over all RGB bytes for each of 96 consecutive pairs. Units are levels on a 0–255 scale. The clock wraps midway through each sequence.

| UTC | Mean | Median | Largest pair | Wrap pair |
| --- | ---: | ---: | ---: | ---: |
| 01:00 | 0.1012 | 0.0997 | 0.1103 | 0.0904 |
| 07:00 | 0.1226 | 0.1227 | 0.1267 | 0.1180 |
| 13:00 | 0.1619 | 0.1616 | 0.1668 | 0.1575 |
| 22:00 | 0.2213 | 0.2176 | 0.2399 | 0.2161 |

The overall mean was 0.1518. No frame-wide spikes appeared in the 384 pairs. Rain produced the highest differences. This finite test excludes intentional live text changes and cannot rule out every localized artifact over a full day.

I also ran a one-second 640 × 360, 12 fps test against an unreachable radio URL, then repeated it with a simulated EGL failure. Each path closed stdout after exactly 8,294,400 bytes. The classic renderer needed one change to return normally on completion so Python could reap its daemon workers. It retains its original visuals and performance limitations.
