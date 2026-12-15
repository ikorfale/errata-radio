"""Check the hourly score without rendering a day of audio.

Use PYTHONPATH=. for the new score, or PYTHONPATH=<base> and --baseline
to print the same join and tonic statistics for the previous revision.
"""
import argparse
from collections import Counter
from itertools import product
import math

import numpy as np

import synth


MIDNIGHT = 499128  # UTC hours since epoch, 10 December 2026


def check_bridge(a, b):
    steps = [abs(x - y) for x, y in zip(a, b)]
    assert len(a) == len(b) == 4 and steps.count(0) >= 2 and max(steps) <= 2, (a, b)


def all_keys():
    keys = list(product(range(12), synth.SCALES))
    for (root, mode), (next_root, next_mode) in product(keys, repeat=2):
        scale = [(root + p) % 12 for p in synth.SCALES[mode]]
        target = synth._opening(dict(root=next_root, scale=next_mode))
        degree, out = synth._bridge(scale, (50, 55, 60, 65), target)
        check_bridge(out, target)
        assert scale[degree] in {m % 12 for m in out}
        assert sum(m % 12 in scale for m in out) >= 2
    print('Checked', len(keys) ** 2, 'key pairs')


def check_melody(mv):
    sung = set(synth.voice.phrase_slots(mv['hour']))
    slots = synth.motif_slots(mv, sung)
    assert len(slots) == len(synth.ENTRIES) and slots == sorted(set(slots))
    lines = []
    for index, i in enumerate(slots):
        assert i not in sung and i - 1 not in sung
        degree = synth.chord_for(mv, i)[0]
        variation, notes = synth.motif_notes(mv, degree, index)
        duration = (2 + sum(n for _, _, n in notes)) * 30 / mv['bpm'] + 0.6
        assert duration < (1 + synth.OVERLAP) * mv['slot']
        assert duration <= mv['slot'] or i + 1 not in sung
        assert all((m - mv['root']) % 12 in synth.SCALES[mv['scale']] for m, _, _ in notes)
        lines.append((variation, notes))
    assert lines[0] == lines[1] and len(lines[-1][1]) == 2
    assert {v for v, _ in lines} >= {'inversion', 'augmented', 'fragment'}
    for i in sung:
        # Exercise the actual voice planner, including on borrowed bridges.
        synth.voice.plan(mv['hour'], i, lambda text: len(text.split()))


def seam(hour):
    # Compare a one-sample change at the hour to its one-second neighbourhood.
    from calib_lufs import lufs
    at = hour * 3600 - 30
    skip = [(h, i) for h in (hour - 1, hour) for i in synth.voice.phrase_slots(h)]
    radio = synth.Radio(at, skip_voice=skip)
    x = np.concatenate([radio.render() for _ in range(30)], axis=1)
    diff = abs(np.diff(x, axis=1))
    edge = 30 * synth.SR - 1
    radius = synth.SR // 2
    step = diff[:, edge].max() / diff[:, edge - radius:edge + radius].max()
    loudness, peak = lufs(x)
    print('  LUFS, dBTP, step / local max', loudness, peak, round(step, 3), flush=True)
    assert peak < -1 and step < 1


def day(baseline, audio):
    common, motion, tonic_gaps = [], [], Counter()
    # Include the WAV's incoming midnight in addition to the 24 outgoing joins.
    for hour in range(MIDNIGHT - 1, MIDNIGHT + 24):
        mv, nxt = synth.movement(hour), synth.movement(hour + 1)
        count = math.ceil(3600 / mv['slot'])
        rows = [synth.chord_for(mv, i) for i in range(count)]
        a, b = rows[-1][1], synth.chord_for(nxt, 0)[1]
        pcs = {m % 12 for m in a} & {m % 12 for m in b}
        held = sorted(set(a) & set(b))
        print(f'{hour + 1 - MIDNIGHT:02d}:00', mv['key'], '->', nxt['key'],
              len(pcs), 'common, held', *(synth.NOTE[m % 12] + str(m // 12 - 1) for m in held))
        if not baseline:
            check_bridge(a, b)
            last = synth._last_pad(mv['slot'])
            assert rows[last] == rows[-1]
            assert 3600 - last * mv['slot'] >= synth.OVERLAP * mv['slot']
            check_melody(mv)
        if hour >= MIDNIGHT:
            if audio:
                seam(hour + 1)
            common.append(len(pcs))
            motion.extend(abs(np.diff([notes for _, notes in rows], axis=0)).ravel())
            tonic_gaps.update(np.diff([i for i, (d, _) in enumerate(rows) if d == 0]).tolist())
    print('Mean shared classes', np.mean(common), 'mean absolute step', np.mean(motion))
    print('Tonic gaps (slots)', sorted(tonic_gaps.items()))
    print('Share exactly eight slots apart', tonic_gaps[8] / sum(tonic_gaps.values()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', action='store_true', help='report only on the old renderer')
    parser.add_argument('--audio', action='store_true', help='also render a minute across each of the 24 joins')
    args = parser.parse_args()
    day(args.baseline, args.audio)
    if not args.baseline:
        all_keys()
