"""Check all 90 mechanism runs, then gate the preregistered reading on the v2 baseline."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import math
from statistics import median
import struct

from contrast_pool_v2 import HERE, key, sidecar
from contrast_read_v2 import same_sha
from mechanism_run import CELLS, PAIRS, ROWS, selected_v2

RESULT = HERE / "RESULT_mechanism.md"
EVENING = (499341, 499342)  # 2026-12-18 21 and 22 UTC
LIVE = ("full", "live", "on")
FROZEN = ("full", "frozen", "on")


def index_runs(v2, rows):
    """Require exactly one recording and the complete factorial for every frozen ID."""
    by = {i: {} for i in v2}
    commits = {name: sidecar(HERE / "out" / name)["commit"] for name in {i[0] for i in v2}}
    for row in rows:
        i = key(row)
        if i not in by or row["hz"] != v2[i]["A0"]["hz"] or row["commit"] != commits[i[0]]:
            raise ValueError(f"Unexpected capture or note {i}")
        if row["run"] == "A0":
            cell = "A0"
        elif row["run"] == "cell" and (row["E"], row["F"], row["R"]) in CELLS:
            cell = row["E"], row["F"], row["R"]
        else:
            raise ValueError(f"Unexpected run for {i}")
        if cell in by[i]:
            raise ValueError(f"Duplicate {cell} for {i}")
        by[i][cell] = row
    for i, runs in by.items():
        missing = {"A0", *CELLS} - runs.keys()
        if missing:
            raise ValueError(f"Missing {missing} for {i}")
    return by


def trajectory(row):
    """Compare the actual gain pairs as doubles, without rounding or tolerance."""
    pairs = row.get("gains")
    if not pairs or any(len(pair) != 2 or not all(map(math.isfinite, pair)) for pair in pairs):
        return None
    return b"".join(struct.pack("!dd", *pair) for pair in pairs)


def checks(by, v2, lines):
    errors = [[], [], [], []]
    for i, runs in by.items():
        if not same_sha({**runs, "v2": v2[i]["A0"]}, "pcm_sha", (LIVE, "A0", "v2")):
            errors[0].append(i)
        if not same_sha(runs, "pcm_sha", (LIVE, FROZEN)):
            errors[1].append(i)
        if not same_sha(runs, "tgt_sha", CELLS):
            errors[2].append(i)
        original = trajectory(runs["A0"])
        if not original or any(trajectory(runs["early", "frozen", r]) != original for r in ("on", "off")):
            errors[3].append(i)

    descriptions = [
        "Identity. Full/live/on PCM SHA-256 matches both v2 A0 and the separate A0 recording.",
        "Freeze is exact. Full/frozen/on and full/live/on have identical PCM SHA-256.",
        "Target untouched. The target signal added to the mix has the same SHA-256 in all eight cells.",
        "Freeze holds. Both early/frozen runs match every A0 gain pair, including block count.",
    ]
    lines.extend(["## Checks before reading", ""])
    for n, (description, bad) in enumerate(zip(descriptions, errors), 1):
        status = "FAIL" if bad else "PASS"
        lines.append(f"{n}. **{status} ({len(by) - len(bad)}/{len(by)})** {description}")
        if bad:
            lines.append("   Failed IDs " + ", ".join(f"`{i}`" for i in bad))
    if any(errors):
        raise ValueError("One or more checks failed")


def db(value):
    # v2 records pre_w to 0.01 dB. Preserve half steps in even-sized medians.
    x = Decimal(str(value))
    if not x.is_finite():
        raise ValueError("Non-finite pre_w")
    return x


def delta(runs, f, r):
    return db(runs["full", f, r]["pre_w"]) - db(runs["early", f, r]["pre_w"])


def baseline(by, v2, lines):
    lines.extend(["", "## Baseline against v2", "",
                  "Both hourly medians must have the specified sign and be within 0.50 dB of v2.", "",
                  "| 18.12 UTC | Notes | v2 A0 − S2 (dB) | Live/on dE (dB) | Check |",
                  "|---|---:|---:|---:|---|"])
    passed = []
    for h, sign in zip(EVENING, (1, -1)):
        ids = [i for i in by if i[1] == h]
        ref = median(db(v2[i]["A0"]["row"]["split"]["pre_w"]) -
                     db(v2[i]["S2"]["row"]["split"]["pre_w"]) for i in ids)
        actual = median(delta(by[i], "live", "on") for i in ids)
        ok = sign * actual > 0 and abs(actual - ref) <= Decimal("0.50")
        passed.append(ok)
        lines.append(f"| {h % 24} | {len(ids)} | {ref:+.3f} | {actual:+.3f} | {'PASS' if ok else 'FAIL'} |")
    if not all(passed):
        raise ValueError("The live/on baseline did not reproduce v2")


def change(before, after):
    """Apply the 50% rule in either direction to the magnitude of the median."""
    if not before:
        raise ValueError("A zero reference median makes the relative change undefined")
    difference = abs(after) - abs(before)
    percent = f"{100 * difference / abs(before):+.1f}%"
    return percent, 2 * abs(difference) >= abs(before)


def interaction(d):
    return (d["live", "off"] - d["live", "on"]) - (d["frozen", "off"] - d["frozen", "on"])


def report(by, lines):
    ids = sorted(by, key=lambda i: i[1:])
    evening = [i for i in ids if i[1] in EVENING]
    groups = [("All 10 notes", ids), ("18.12 21–22 UTC only (9)", evening)]
    d = {i: {pair: delta(by[i], *pair) for pair in PAIRS} for i in ids}
    lines.extend(["", "## Previous-note effect", "",
                  "dE = P(full) − P(early) in dB. Positive values mean the full note raised the pre-window level.",
                  "Columns give follower/reverb settings. The v2 indices `k` and `j` start at zero.", "",
                  "| UTC (2026) | Hour ID | k | j | Live/on | Live/off | Frozen/on | Frozen/off |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"])
    for i in ids:
        _, h, k, j = i
        stamp = datetime.fromtimestamp(h * 3600, timezone.utc).strftime("%d.%m %H")
        values = " | ".join(f"{d[i][pair]:+.2f}" for pair in PAIRS)
        lines.append(f"| {stamp} | {h} | {k} | {j} | {values} |")

    medians = {}
    for label, notes in groups:
        m = {pair: median(d[i][pair] for i in notes) for pair in PAIRS}
        medians[label] = m
        values = " | ".join(f"**{m[pair]:+.3f}**" for pair in PAIRS)
        lines.append(f"| **Median, {label}** | | | | {values} |")

    at22 = [i for i in evening if i[1] == EVENING[1]]
    live22, frozen22 = (median(d[i][f, "on"] for i in at22) for f in ("live", "frozen"))
    flip = live22 * frozen22 < 0
    lines.extend(["", "## Preregistered verdicts", "",
                  "These verdicts apply only **in this renderer on this evening**.", "",
                  "The percentages show how much the magnitude of median dE changed. The follower comparison",
                  "uses frozen/on relative to live/on. The reverb comparison uses frozen/off relative to frozen/on.",
                  "A change of at least 50% in either direction qualifies.", "",
                  f"At 22 UTC with reverb on, median dE was {live22:+.3f} dB with the follower live and",
                  f"{frozen22:+.3f} dB with it frozen. "
                  + ("The sign flip also qualifies." if flip else "There was no sign flip."), "",
                  "The last column is the median of the per-note contrast "
                  "`(live/off − live/on) − (frozen/off − frozen/on)`. The preregistered cutoff is ≥ 1 dB.", "",
                  "| Sample | Freeze | Follower contributes | Reverb off | Reverb contributes | Median contrast (dB) |",
                  "|---|---:|---|---:|---|---:|"])
    neither = []
    for label, notes in groups:
        m = medians[label]
        pct_f, follower = change(m["live", "on"], m["frozen", "on"])
        pct_r, reverb = change(m["frozen", "on"], m["frozen", "off"])
        joint = median(interaction(d[i]) for i in notes)
        named = " (interaction)" if joint >= 1 else " (below cutoff)"
        lines.append(f"| {label} | {pct_f} | {'Yes' if follower or flip else 'No'} | {pct_r} | "
                     f"{'Yes' if reverb else 'No'} | {joint:+.3f}{named} |")
        if not (follower or flip or reverb):
            neither.append(label)
    if neither:
        lines.extend(["", f"Neither qualifies for {', '.join(neither)}. The cause lies elsewhere. "
                      "This test does not identify a third mechanism."])


def main():
    lines = ["# Mechanism test of the pre-window level", "",
             "[Frozen protocol](PREREG_mechanism.md) · [Render rows](out/mechanism_rows.jsonl)", ""]
    try:
        _, v2 = selected_v2()
        with ROWS.open() as src:
            by = index_runs(v2, map(json.loads, src))
        if sum(i[1] in EVENING for i in by) != 9:
            raise ValueError("Expected nine notes from 18.12 21–22 UTC")
        lines.extend(["All 10 notes rejected in the [v2 A0 rows](out/contrast_rows_v2.jsonl) were retained.",
                      "Each had one A0 recording and eight experimental renders, for 90 fresh processes.",
                      "Each used a clean checkout of its capture commit and the [frozen voice](v2_voice_frozen.json).",
                      "The 17.12 06 UTC voice was reconstructed and frozen in v2.", "",
                      "P is v2’s `pre_w` from 160 to 10 ms before onset. The protocol describes the S2 endpoint",
                      "as “before the pre-window”. This run used the specified [v2 S2 code](contrast_run_v2.py),",
                      "whose 35 ms fade ends 160 ms before onset, at the start of that window.",
                      "With reverb off, the mix was `0.55 * out` from the start of warm-up.", ""])
        checks(by, v2, lines)
        baseline(by, v2, lines)
        report(by, lines)
    except (OSError, ValueError, KeyError, TypeError, InvalidOperation) as error:
        lines.extend(["", f"**STOP.** {error}. No further reading or verdicts."])
        RESULT.write_text("\n".join(lines) + "\n")
        raise SystemExit(lines[-1]) from None
    RESULT.write_text("\n".join(lines) + "\n")
    print(RESULT)


if __name__ == "__main__":
    main()
