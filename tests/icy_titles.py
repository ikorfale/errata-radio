"""In-stream titles: audio must come out byte for byte whatever the chunk sizes, titles only when they change. Then a live check.
usage: icy_titles.py [URL ...]   with URLs: read ~6 s of each with and without Icy-MetaData"""
import os, random, sys, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import relay as R

def parse(b, n):
    audio, seen, i = b"", [], 0
    while i < len(b):
        audio += b[i:i + n]; i += n
        if i >= len(b): break
        k = b[i] * 16; m = b[i + 1:i + 1 + k]; i += 1 + k
        if k: seen.append(m.rstrip(b"\0").decode())
    return audio, seen

for seed in range(300):
    r = random.Random(seed); data = r.randbytes(r.randint(0, 120000)); T = ["A - b", "Longwave - Midnight in Nukuʻalofa, Happy New Year", "", "it's; 'x'" * r.randint(1, 900)]
    cur = [T[0]]; w = R.Icy(lambda: cur[0]); out, i, used = b"", 0, []
    while i < len(data):
        k = r.choice([1, 417, 418, 15999, 16000, 16001, 40000]); out += w.feed(data[i:i + k]); i += k
        if r.random() < .3: cur[0] = r.choice(T)
    a, seen = parse(out, R.METAINT); assert a == data, seed
    assert all(s.startswith("StreamTitle='") and s.endswith("';") and "'" not in s[13:-2] for s in seen), seed
    assert all(x != y for x, y in zip(seen, seen[1:])), seed
d = {"movement": "Low Tide", "key": "Eb phrygian", "new_year": {"struck": None}}
assert R.title_of(d, "Longwave") == "Longwave - Low Tide (Eb phrygian)" and R.title_of({}, "x") == ""
assert R.title_of({**d, "new_year": {"struck": {"places": "London"}}}, "Longwave") == "Longwave - Midnight in London, Happy New Year"
print("ok 300 random streams")
for u in sys.argv[1:]:
    for ask in (True, False):
        q = urllib.request.Request(u, headers={"User-Agent": "errata-check", **({"Icy-MetaData": "1"} if ask else {})})
        with urllib.request.urlopen(q, timeout=15) as s: n = s.headers.get("icy-metaint"); b = s.read(96000)
        if not ask: assert n is None and b"StreamTitle" not in b; fr = R.Framer().feed(b); print(u, "plain: no titles,", len(fr), "frames"); continue
        assert n, (u, "no icy-metaint"); a, seen = parse(b, int(n)); fr = R.Framer().feed(a)
        print(u, seen, len(fr), "frames,", len(a) - sum(map(len, fr)), "bytes outside frames"); assert seen
