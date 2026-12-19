"""Provenance gate of PREREG_contrast_v2 for the four v2 captures (read-only; refuses, never repairs)."""
import glob, json, os, sys
os.chdir(os.path.dirname(os.path.abspath(__file__)))
rows, bad = [], 0
for f in sorted(glob.glob('out/masking-*-v2-*.jsonl.prov.json')):
    p = json.load(open(f)); why = []
    if p['dirty']: why.append(f"dirty {p['dirty']}")
    extra = {k for k in p['env'] if k != 'MASK_TAG'}
    if extra: why.append(f"env override {sorted(extra)}")
    if p['voice_slots_cached'] != p['voice_slots_planned']: why.append('voice slots planned but not cached')
    hours = sorted(p['voice_slots_planned'])
    rows.append((f, hours, p['commit'][:7], p['sha256_16'], why)); bad += bool(why)
shas = {json.dumps(r[3], sort_keys=True) for r in rows}
for f, h, c, s, why in rows:
    tag = ', '.join(f"{x} {'pruned; rerender frozen' if x == '499302' else 'capture-time freeze'}" for x in h)
    print(f"{os.path.basename(f)}  hours {','.join(h)}  commit {c}  {'REFUSED: ' + '; '.join(why) if why else 'ok'}  [{tag}]")
print(f"{len(rows)} captures, {bad} refused; code sha sets across captures: {len(shas)} ({'same' if len(shas)==1 else 'DIFFER'})")
sys.exit(1 if bad or len(shas) != 1 or len(rows) != 4 else 0)
