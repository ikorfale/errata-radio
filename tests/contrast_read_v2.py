"""Check the frozen contrast first, then read all hours and omit the reconstruction."""
import argparse
import json
import math
import re
from datetime import datetime, timezone

from contrast_pool_v2 import again_keys, key, load_pool, out_dir, provenance
from masking_gate import dec
from paired_table import paired_table, render

RECONSTRUCTED = 499302
ARMS = ("D", "S1", "S2", "G")


def stamp(hour):
    return datetime.fromtimestamp(hour * 3600, timezone.utc).strftime("%Y-%m-%d %H:00")


def gate(note):
    if note is None or any(note.get(f) is None for f in ("found", "share_w", "amp_w")):
        return None
    return dec(note["found"], note["share_w"], note["amp_w"], 0.0, -5)


def index_rows(pool, rows):
    frozen = {key(p): p for p in pool}
    by = {i: {} for i in frozen}
    if len(by) != len(pool):
        raise ValueError("duplicate frozen pool ID")
    for row in rows:
        i, arm = key(row), row["arm"]
        if i not in by or arm not in ("A0", "A0'", "CF", "S1", "S2", "G"):
            raise ValueError(f"unexpected row {i} {arm}")
        if arm in by[i]:
            raise ValueError(f"duplicate row {i} {arm}")
        if any(row.get(k) != v for k, v in frozen[i].items()):
            raise ValueError(f"rendered row does not match the frozen pool for {i} {arm}")
        by[i][arm] = row
    return by


def identity(captured, a0):
    verdict = gate(a0)
    if verdict is None or verdict != gate(captured):
        return False
    # Both values are recorded to hundredths. Allow for float subtraction at the boundary.
    rise = (a0.get("split") or {}).get("rise_w")
    return (rise is not None and abs(rise - captured["split"]["rise_w"]) <= .01 + 1e-12
            and abs(a0["amp_w"] - captured["amp_w"]) <= .01 + 1e-12)


def same_sha(arms, field, names):
    values = [arms.get(name, {}).get(field) for name in names]
    return re.fullmatch("[0-9a-f]{64}", values[0] or "") and len(set(values)) == 1


def check(name, errors):
    if errors:
        raise ValueError(f"check {name} failed for {len(errors)} notes: {errors}")
    print(f"check {name} passed")


def checks(pool, by, labels):
    bad = [key(p) for p in pool if not identity(p["cap"], by[key(p)].get("A0", {}).get("row"))]
    for hour, label in sorted(labels.items()):
        matched = not bad and hour == RECONSTRUCTED and any(i[1] == hour for i in by)
        print(f"{stamp(hour)} UTC  {label}" + ("; A0 rows match" if matched else ""))
    check("1 identity", bad)

    again = again_keys(pool)
    wrong = again ^ {i for i, v in by.items() if "A0'" in v}
    wrong.update(i for i in again if not same_sha(by[i], "pcm_sha", ("A0", "A0'")))
    check(f"2 order ({len(again)} A0/A0' PCM pairs)", sorted(wrong))
    check("3 target unchanged", [i for i, v in by.items()
                                 if not same_sha(v, "tgt_sha", ("A0", "S1", "S2", "CF"))])
    check("4 no harm", [i for i, v in by.items()
                        if gate(v["A0"]["row"]) and gate(v["S1"].get("row")) is not True])
    for i, v in by.items():
        if "G" not in v:
            raise ValueError(f"missing G row for {i}")


def denominator(arms):
    """The only measurement from CF is its linear register power before onset."""
    a0 = arms["A0"]
    tb, power = a0.get("tb"), arms["CF"].get("P_cf")
    if tb is None or power is None:
        return None
    if not (math.isfinite(tb) and math.isfinite(power) and tb >= 0 and power > 0):
        raise ValueError(f"invalid tb or P_cf for {key(a0)}")
    # Evaluate the preregistered ratio directly, never subtract rounded dB fields.
    amp_cf = 10 * math.log10(tb / power) if tb else -math.inf
    n = a0["row"]
    return dec(n["found"], n["share_w"], amp_cf, 0.0, -5)


def band(flips, r):
    if r < 8:
        return "underpowered"
    if flips >= 6 and 2 * flips >= r:
        return "yes"
    if 4 * flips <= r:
        return "no"
    return "unresolved"


def summarize(label, ids, outcomes, total=False):
    rejected = [i for i in ids if i in outcomes]
    r = len(rejected)
    scores = {a: {i: outcomes[i][a] for i in rejected} for a in ARMS}
    bands = {}
    parts = [f"{label}  n={len(ids)} R={r}"]
    for a, values in scores.items():
        flips = sum(x is True for x in values.values())
        missing = sum(x is None for x in values.values())
        bands[a] = band(flips, r)
        parts.append(f"{a}={flips} {bands[a]}" + (f" ({missing} missing)" if missing else ""))
    alone = sum(scores["S2"][i] is True and scores["D"][i] is False and scores["S1"][i] is False
                for i in rejected)
    print("  ".join(parts), f" S2 only={alone}")

    t = paired_table(rejected, scores["D"], scores["S1"])
    if total:
        print(render(t))
    else:
        cells = ", ".join(f"{name} {n}" for name, n in t["cells"].items())
        print(f"    descriptive D x S1, {t['complete']}/{r} complete: {cells}")
    return bands


def reading(title, ids, outcomes, hours):
    print(f"\n{title}")
    for day in sorted({h // 24 for h in hours}):
        for h in sorted(h for h in hours if h // 24 == day):
            summarize(stamp(h), [i for i in ids if i[1] == h], outcomes)
        summarize(stamp(day * 24)[:10] + " day", [i for i in ids if i[1] // 24 == day], outcomes)
    return summarize("TOTAL", ids, outcomes, total=True)


def report(by, labels):
    outcomes = {}
    for i, v in by.items():
        if not gate(v["A0"]["row"]):
            outcomes[i] = {"D": denominator(v), **{a: gate(v[a].get("row")) for a in ARMS[1:]}}

    print("\nFlips among R A0 rejections. Underpowered means R < 8, no verdict.")
    print("Primary D replaces the denominator only. Secondary S1 shortens the tail.")
    print("Secondary S2 removes both effects. S2 only is not attributable.")
    print("Secondary G measures gain sensitivity. A G flip gives no evidence of masking.")
    a = reading("(a) All hours (UTC)", list(by), outcomes, labels)
    b = reading("(b) Without 17.12 06 UTC", [i for i in by if i[1] != RECONSTRUCTED],
                outcomes, set(labels) - {RECONSTRUCTED})
    print("\nVERDICTS (gate measurements only)")
    verdicts = {}
    for arm in ARMS:
        verdict = a[arm] if a[arm] == b[arm] else "not settled by this capture"
        verdicts[arm] = verdict
        role = "primary" if arm == "D" else "secondary"
        print(f"{role} {arm}: {verdict}  (a) {a[arm]}, (b) {b[arm]}")
    reading_text = {
        ("yes", "no"): "Replacing the measured denominator rescues the gate with unchanged post-onset audio.",
        ("no", "yes"): "Shortening the tail rescues the gate. Overlap in the after window drives rejection.",
        ("yes", "yes"): "Both interventions rescue the gate. No single cause is claimed.",
        ("no", "no"): "No qualifying rescue in this sample.",
    }.get((verdicts["D"], verdicts["S1"]))
    if reading_text:
        print(reading_text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    dry = parser.parse_args().dry_run
    labels, refused = provenance(dry)
    print(f"Captures refused at provenance: {len(refused)}")
    for name, reason in sorted(refused.items()):
        print(f"  {name}: {reason}")
    pool = load_pool(dry)
    if dry:
        print(f"Dry run only. Previous-note cutoff > {pool[0]['dry_cut']:g} dB.")
    with (out_dir(dry) / "contrast_rows_v2.jsonl").open() as f:
        by = index_rows(pool, map(json.loads, f))
    checks(pool, by, labels)
    report(by, labels)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"STOP: {error}. No reading.") from None
