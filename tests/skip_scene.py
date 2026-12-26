"""The scene after a jump of 20 minutes: sky equals a scene started at that time, waves do not reset. Run: cd lab/radio && ~/venv-tv/bin/python tests/skip_scene.py"""
import os, sys, time, types
from PIL import Image, ImageChops, ImageStat
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../tv2"))
import scene2 as S
R = lambda: types.SimpleNamespace(now={}, notes=[])
w = time.time(); a = S.Scene(R()); J = 1200
for i in range(4): a.render(w + i / S.FPS)
t0 = time.monotonic(); a.skip(J); x = a.render(w + J + 4 / S.FPS); dt = time.monotonic() - t0
b = S.Scene(R()); b.start = None; y = b.render(w + J + 4 / S.FPS)
im = lambda z: Image.frombytes("RGB", (S.W, S.H), z).crop((0, 0, S.W, S.H // 3))
diff = lambda p, q: sum(ImageStat.Stat(ImageChops.difference(im(p), im(q))).mean) / 3
d = diff(x, y); ref = diff(S.Scene(R()).render(w), y)
print(f"sky differs from a fresh scene by {d:.2f} levels (the un-jumped sky by {ref:.2f}); the jump took {dt:.2f} s"); assert d < .6 and d <= ref
