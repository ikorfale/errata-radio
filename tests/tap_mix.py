"""Measure dry tap levels and replay a full queue across a programme change.

Set PYTHONPATH to the renderer checkout, as for tests/excerpts.py.
"""
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from scipy.signal import resample_poly

import guests
import replay
import synth


def levels(hour):
    """Median K-weighted tap / scheduled bed energy in the attack's first 500 ms."""
    at = hour * 3600 + 1200
    mv = synth.movement(hour)
    skip = [(hour, i) for i in synth.voice.phrase_slots(hour)]
    r = synth.Radio(at, skip_voice=skip)
    r._schedule(at + 4)
    n = synth.SR // 2
    bed = synth.block_energy(r.buf[:, :n])
    result = []
    for y, instrument, base in [(0.15, "bell", 60), (0.75, "pluck", 48)]:
        readings = []
        for i in range(14):
            x = round((i + 0.5) / 14, 3)
            degree, pitch, voice = guests.note_for(x, y, hour)
            expected = base + mv["root"] + synth.SCALES[mv["scale"]][i % 7] + 12 * (i // 7)
            assert (degree, pitch, voice) == (i, expected, instrument)
            tap = guests.render_note(pitch, voice, x, y, (at * 1000, i + 1))
            readings.append(10 * np.log10(synth.block_energy(tap[:, :n]) / bed))
        result.append(np.median(readings))
    print("%-12s bell %5.1f dB, pluck %5.1f dB" % (mv["daypart"], *result), flush=True)
    return result


def burst():
    """Fill both blocks either side of noon, including opposite ends of the field."""
    t0 = 499140 * 3600 - 2
    station = synth.Radio(t0)
    blocks, rows = [], []
    with TemporaryDirectory() as path, patch.object(guests, "LOGDIR", path):
        for k in range(4):
            if k < 2:
                for j in range(12):
                    ok, _ = guests.add(j / 11, j % 2, f"player-{k}-{j}")
                    assert ok
            guests.drain(station)
            blocks.append(station.render())
        live = np.concatenate(blocks, axis=1)
        a = t0 * synth.SR
        copy, _ = replay.render(a, a + live.shape[1], cs=[{"sample": a}], tapped=rows)
    assert len(rows) == 24 and all(row["exact"] for row in rows)
    assert np.array_equal(live, copy)
    peak = 20 * np.log10(abs(resample_poly(live, 4, 1, axis=1)).max())
    print(f"24 taps across noon, sample-identical replay, 4x oversampled peak {peak:.2f} dBFS")
    assert peak < -1


if __name__ == "__main__":
    bell, pluck = np.array([levels(499129 + 3 * i) for i in range(8)]).T
    print("Median pluck minus bell %+.1f dB" % np.median(pluck - bell))
    burst()
