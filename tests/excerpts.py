"""Render or measure the eight instrumental comparisons described in NOTES.md.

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


def render(path, hour):
    # Keep the normal motif exclusions, even if a voice has been cached locally.
    skip = [(hour, i) for i in synth.voice.phrase_slots(hour)]
    radio = synth.Radio(hour * 3600 + 1200, skip_voice=skip)
    blocks = []
    start = time.perf_counter()
    for i in range(45):
        blocks.append(radio.render())
        if i == 29:
            minute = time.perf_counter() - start
    elapsed = time.perf_counter() - start
    pcm = np.round(np.concatenate(blocks, axis=1).T * 32767).astype('<i2')
    wavfile.write(path, synth.SR, pcm)
    print(path, 'seconds for 60s and 90s', minute, elapsed, flush=True)


def measure(path):
    result = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path),
                             '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                            capture_output=True, text=True, check=True)
    summary = result.stderr.split('Summary:')[-1]
    loudness, peak = re.findall(r'(?:I:|Peak:)\s+([-\d.]+)', summary)
    sr, pcm = wavfile.read(path)
    assert sr == synth.SR and pcm.shape == (90 * sr, 2)
    x = pcm.astype(float) / 32768
    frames = x[:len(x) // 4096 * 4096].reshape(-1, 4096, 2)
    spectrum = np.fft.rfft(frames * np.hanning(4096)[None, :, None], axis=1)
    centroid = np.average(np.fft.rfftfreq(4096, 1 / sr), weights=abs(spectrum).mean(axis=(0, 2)))
    crest = 20 * np.log10(abs(x).max() / np.sqrt((x * x).mean()))
    diff = abs(np.diff(x, axis=0))
    edges = diff[2 * sr - 1::2 * sr]
    print(path, 'LUFS, dBTP, Hz, crest dB', loudness, peak, round(centroid), round(crest, 2),
          'max channel mean', abs(x.mean(axis=0)).max(),
          'max edge step / max step', edges.max() / diff.max(), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label', choices=['before', 'after'])
    parser.add_argument('--measure', action='store_true', help='analyse existing files only')
    args = parser.parse_args()
    Path('out').mkdir(exist_ok=True)
    for i, dp in enumerate(synth.DAYPARTS):
        path = Path('out') / f"{args.label}_{dp['id']}.wav"
        if args.measure:
            measure(path)
        else:
            render(path, 499129 + 3 * i)
