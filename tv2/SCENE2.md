# Longwave at the headland

From the repository root, use Python 3.10+ and FFmpeg with libx264 and AAC.
The renderer builds a small CPU shader in a private temporary directory at startup.
It uses the system C compiler or, if `cc` is absent, the pip package `ziglang`.
Noto Serif Italic and Noto Sans are optional. DejaVu, macOS fonts and Pillow's built-in font are fallbacks.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install 'Pillow>=10.1' ephem
command -v cc >/dev/null || python3 -m pip install ziglang
TV_SECONDS=60 tv2/stream.sh out.mp4
```

For continuous output, omit `TV_SECONDS` or set it to 0. On Linux, run
`taskset -c 0-2 tv2/stream.sh "$RTMP_URL"` to confine the entire pipeline to three
available CPUs. Set `TV_SCENE=scene.py` for the original renderer and its dependencies.
The default station is `https://radio.errata.page`. Set `RADIO_URL=http://127.0.0.1:8795`
for a co-located station.

`python3 tv2/scene2.py` writes paced RGB24 to stdout. Defaults are
`TV_W=1280 TV_H=720 TV_FPS=24`. Dimensions scale the 16∶9 composition.
`TV_SHIFT_H` adds fractional hours to the UTC scene clock, keeping live audio,
titles and listener timing. For example, preview 18:35 UTC with

```sh
TV_SHIFT_H=$(python3 -c 'import time; print(18+35/60-time.time()%86400/3600)') \
  TV_SECONDS=60 tv2/stream.sh dusk.mp4
```

## Rendering

PyEphem computes solar and lunar angles and the illuminated fraction for
5° N, 6.5° W, chosen for the station's UTC schedule. The panorama compresses
azimuth and enlarges the discs for readability. Stars, the Milky Way and occasional
auroras are artistic. The sky combines an elevation-dependent scattering model,
horizon haze and two noise-based cloud decks with light-direction shadow samples.
A background thread computes sky states three seconds apart. Each frame interpolates
between them, then shades moving wave slopes, reflections, surf, the rotating
lantern beam and weather. Pillow rasterizes the rock faces, trees and tower once.

The radio thread reads only `now.json` and `taps.json`. Bounded queues deduplicate
notes by time and ID. Changes in BPM, brightness, chord and rain are smoothed.
The last good state survives outages. FFmpeg reads `stream.mp3` separately and
retries disconnects. A complete audio outage can still stall the muxer.

## Linux measurements

Measured on an Ubuntu 24.04 ARM64 VM on Apple M5, three vCPUs, no GPU,
Python 3.12, GCC, Pillow 13.0, PyEphem 4.2.1, FFmpeg 6.1.1.
At 1280×720, 480 unpaced rainy night frames after warm-up took 11.22 s
(42.8 fps, 0.98 CPU cores). This run used fixed metadata and omitted pipe I/O.

With live station data, MP3 input and x264 at 3 Mbit/s, the 1,840 s rainy
night run produced 44,160 frames at 24 fps and 1,840 s of AAC. Wall time
including startup was 1,842.98 s. User plus system CPU time was 1,430.53 s,
or **0.78 cores on average** (about 0.48 rendering and 0.29 encoding).
At five-second intervals the renderer's RSS stayed between 88.04 and
88.16 MiB, constant over the last ten minutes. FFmpeg fluctuated between
146.8 and 192.1 MiB in those samples. This is a local VM measurement.
Repeat on the target server before a multi-day broadcast.
