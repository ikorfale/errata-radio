"""Render or measure eight programmes and a midnight transition, without vocals.

Set PYTHONPATH to the checkout to audition. Analysis uses FFmpeg's ebur128 filter.
"""
import argparse
from pathlib import Path
import re
import subprocess
import time

import numpy as np
from scipy.io import wavfile

import synth


MIDNIGHT = 499128 * 3600  # 10 December 2026, UTC


def windows():
    for i, dp in enumerate(synth.DAYPARTS):
        yield dp['id'], MIDNIGHT + (1 + 3 * i) * 3600 + 1200, 90
    # Night Rain to Deep Night. The original voicings shared no pitch class.
    yield 'boundary', MIDNIGHT - 120, 240


def render(path, t0, seconds):
    # Keep the normal motif exclusions, even if a voice has been cached locally.
    hours = range(t0 // 3600, (t0 + seconds) // 3600 + 1)
    skip = [(hour, i) for hour in hours for i in synth.voice.phrase_slots(hour)]
    radio = synth.Radio(t0, skip_voice=skip)
    blocks = []
    start = time.perf_counter()
    for i in range(seconds // 2):
        blocks.append(radio.render())
        if i == 29:
            minute = time.perf_counter() - start
    elapsed = time.perf_counter() - start
    pcm = np.round(np.concatenate(blocks, axis=1).T * 32767).astype('<i2')
    wavfile.write(path, synth.SR, pcm)
    print(path, f'seconds for 60s and {seconds}s', minute, elapsed, flush=True)


def measure(path, seconds):
    result = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path),
                             '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                            capture_output=True, text=True, check=True)
    summary = result.stderr.split('Summary:')[-1]
    loudness, peak = re.findall(r'(?:I:|Peak:)\s+([-\d.]+)', summary)
    sr, pcm = wavfile.read(path)
    assert sr == synth.SR and pcm.shape == (seconds * sr, 2) and pcm.dtype == np.int16
    x = pcm.astype(float) / 32768
    frames = x[:len(x) // 4096 * 4096].reshape(-1, 4096, 2)
    freq = np.fft.rfftfreq(4096, 1 / sr)
    magnitude = np.zeros_like(freq)
    power = np.zeros_like(freq)
    for i in range(0, len(frames), 64):
        batch = frames[i:i + 64] * np.hanning(4096)[None, :, None]
        spectrum = abs(np.fft.rfft(batch, axis=1))
        magnitude += spectrum.sum(axis=(0, 2))
        power += (spectrum ** 2).sum(axis=(0, 2))
    centroid = np.average(freq, weights=magnitude)

    def band_db(lo, hi):
        return round(10 * np.log10(power[(freq >= lo) & (freq < hi)].sum() / power.sum()), 2)

    crest = 20 * np.log10(abs(x).max() / np.sqrt((x * x).mean()))
    diff = abs(np.diff(x, axis=0))
    edges = diff[2 * sr - 1::2 * sr]
    print(path, 'LUFS, dBTP, Hz, crest dB', loudness, peak, round(centroid), round(crest, 2),
          '2-6 / 8-20 kHz dB relative to total', band_db(2000, 6000), band_db(8000, 20000),
          'max channel mean', abs(x.mean(axis=0)).max(),
          'max edge step / max step', edges.max() / diff.max(), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label', choices=['before', 'after'])
    parser.add_argument('--measure', action='store_true', help='analyse existing files only')
    args = parser.parse_args()
    Path('out').mkdir(exist_ok=True)
    for name, t0, seconds in windows():
        path = Path('out') / f"{args.label}_{name}.wav"
        if args.measure:
            measure(path, seconds)
        else:
            render(path, t0, seconds)
