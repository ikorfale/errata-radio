"""Freeze the seeded v2 pool. Use --dry-run for the separate 13–14 UTC smoke test.

Run this first and record the SHA-256 of the JSON file before rendering. Selection
never scores a gate. The original masking note is kept verbatim for check 1.
To reproduce the non-experimental smoke test, use --dry-run --dry-cut 0.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "v2_voice_frozen.json"
CUT, SEED, N_DRAW = 6.31, 20261217, 40
FREEZE = datetime(2026, 12, 19, 6, tzinfo=timezone.utc)
DRY_HOURS = (499333, 499334)


def out_dir(dry_run):
    if dry_run:
        return HERE / "out" / "dryrun_v2"
    if datetime.now(timezone.utc) < FREEZE:
        raise SystemExit(f"v2 pool is embargoed until {FREEZE.isoformat()}. Use --dry-run.")
    return HERE / "out"


def sources(dry_run):
    """Use a closed list so an extra test capture cannot enter either draw."""
    root = out_dir(dry_run)
    if dry_run:
        return {root / "masking-1797552000-dryrun-13-14.jsonl": DRY_HOURS}
    return {root / f"masking-{day}-v2-{h}-{h+1}.jsonl": (day // 3600 + h, day // 3600 + h + 1)
            for day in (1797465600, 1797552000) for h in (6, 21)}


def sidecar(path):
    return json.loads(path.with_name(path.name + ".prov.json").read_text())


def refusal(record, hours):
    reasons = []
    if record["dirty"]:
        reasons.append(f'uncommitted code changes {record["dirty"]}')
    overrides = sorted(k for k in record["env"] if k.startswith(("MASK_", "RADIO_")) and k != "MASK_TAG")
    if overrides:
        reasons.append("environment overrides " + ", ".join(overrides))
    for hour in map(str, hours):
        planned = record["voice_slots_planned"].get(hour)
        cached = record["voice_slots_cached"].get(hour)
        if planned is None or cached is None:
            reasons.append(f"{hour} missing voice slot provenance")
        elif missing := sorted(set(planned) - set(cached)):
            reasons.append(f"{hour} uncached slots {missing}")
    return ", ".join(reasons)


def provenance(dry_run):
    labels, refused = {}, {}
    manifest = None if dry_run else json.loads(MANIFEST.read_text())
    for path, hours in sources(dry_run).items():
        try:
            reason = refusal(sidecar(path), hours)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            reason = f"invalid provenance ({exc})"
        if reason:
            refused[path.name] = reason
            continue
        for h in hours:
            if dry_run:
                labels[h] = "dry run, voice_cache"
            elif h == 499302:
                # The remainder describes the check to perform, not its outcome.
                labels[h] = manifest["provenance"][str(h)].split("; report")[0]
            else:
                # The 18.12 morning pair has _origin only, no provenance entry.
                detail = manifest["provenance"].get(str(h)) or manifest["hours"][str(h)]["_origin"]
                labels[h] = f"capture-time freeze ({detail})"
    return labels, refused


def key(p):
    return p["file"], p["hour"], p["k"], p["j"]


def again_keys(pool):
    return {key(p) for p in random.Random(SEED).sample(pool, min(5, len(pool)))}


def candidates(path, hours, cut=CUT):
    seen = set()
    with path.open() as f:
        for line in f:
            r = json.loads(line)
            h, k = r["hour"], r["k"]
            if h not in hours or (h, k) in seen:
                raise ValueError(f"{path}: unexpected or duplicate appearance {h}/{k}")
            seen.add((h, k))
            for j, note in enumerate(r["notes"][1:], 1):
                prev = r["notes"][j-1].get("split")
                if note["repeat"] or not note["found"] or not note.get("split") or not prev:
                    continue
                if prev["rise_w"] > cut:
                    yield dict(file=path.name, hour=h, hod=h % 24, k=k, j=j, hz=note["hz"],
                               prev_rise=prev["rise_w"], rise=note["split"]["rise_w"],
                               pre_d=note["split"]["pre_d"], cap=note)
    if {h for h, k in seen} != set(hours):
        raise ValueError(f"{path}: missing capture hour")


def load_pool(dry_run):
    path = out_dir(dry_run) / "contrast_pool_v2.json"
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != path.with_suffix(".sha256").read_text().strip():
        raise ValueError(f"{path}: frozen pool SHA-256 mismatch")
    pool = json.loads(data)
    labels, _ = provenance(dry_run)
    files = {p.name: hours for p, hours in sources(dry_run).items()}
    if not pool or len(pool) > (3 if dry_run else N_DRAW) or len({key(p) for p in pool}) != len(pool):
        raise ValueError("Empty, oversized or duplicate pool")
    for p in pool:
        if p["hour"] not in labels or p["hour"] not in files.get(p["file"], ()):
            raise ValueError(f"Unexpected or refused source for {key(p)}")
    return pool


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--dry-cut", type=float, metavar="DB",
                        help="dry run only: exercise the arms when no previous note clears 6.31 dB")
    args = parser.parse_args()
    dry = args.dry_run
    if args.dry_cut is not None and not dry:
        parser.error("--dry-cut requires --dry-run")
    cut = CUT if args.dry_cut is None else args.dry_cut
    labels, refused = provenance(dry)
    rows = [p for path, hours in sources(dry).items() if path.name not in refused
            for p in candidates(path, hours, cut)]
    rows.sort(key=key)
    random.Random(SEED).shuffle(rows)
    pool = rows[:3 if dry else N_DRAW]
    if dry:
        for p in pool:
            p["dry_cut"] = cut
    counts = Counter(p["hour"] for p in pool)
    for path, hours in sources(dry).items():
        if path.name in refused:
            print(f"{path.name} refused: {refused[path.name]}")
            continue
        print(f"{path.name}  n={sum(counts[h] for h in hours)}")
        for h in hours:
            label = labels[h] + (f", dry cut > {cut:g} dB" if dry else "")
            print(f"  {h}  {h % 24:02d} UTC  n={counts[h]}  {label}")
    if not pool:
        raise SystemExit("Empty pool")
    path = out_dir(dry) / "contrast_pool_v2.json"
    data = (json.dumps(pool, indent=2, sort_keys=True) + "\n").encode()
    digest = hashlib.sha256(data).hexdigest()
    if not dry and path.exists() and path.read_bytes() != data:
        raise SystemExit(f"Refusing to replace a different frozen pool at {path}")
    path.write_bytes(data)
    path.with_suffix(".sha256").write_text(digest + "\n")
    print(f"pool sha256 {digest}")


if __name__ == "__main__":
    main()
