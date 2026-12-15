"""Compare every adjacent RGB pair, with frozen metadata and camera."""

import json
from pathlib import Path
import numpy as np
from scene import Scene, context, RadioState, FPS

scene = Scene(context())
state = RadioState()
state.now = json.loads(Path("sample_now.json").read_text())
state.now.pop("daypart_title")
for hour in (1, 7, 13, 22):
    diffs = []
    for j in range(4 * FPS + 1):
        # Cross the animation clock rollover midway through each sequence.
        t = 9983 + j / FPS
        frame = scene.frame(1797292800 + 3600 * hour + j / FPS, state, t, static=True)
        rgb = np.frombuffer(frame, np.uint8)
        if j:
            diffs.append(np.abs(np.subtract(rgb, prev, dtype=np.int16)).mean())
        prev = rgb
    print(
        f"{hour:02}:00   mean {np.mean(diffs):.4f}   median {np.median(diffs):.4f}   max {max(diffs):.4f}   rollover {diffs[2 * FPS - 1]:.4f}",
        flush=True,
    )
