"""Render one still per UTC slot and two controlled lunar phases."""
import math
from pathlib import Path
from scene import W, H, Scene, RadioState, context
from scene_classic import ORDER
import json
from PIL import Image

out = Path("out/stills")
out.mkdir(exist_ok=True, parents=True)
s = Scene(context())
st = RadioState()
st.now = json.loads(Path("sample_now.json").read_text())
del st.now["daypart_title"]
sheet = Image.new("RGB", (1280, 1800))
for j, name in enumerate(ORDER + ["new-moon", "full-moon"]):
    utc = 1797292800 + (j % 8 * 3 + 1) * 3600 if j < 8 else 1797296400
    im = Image.frombytes(
        "RGB", (W, H), s.frame(utc, st, 0, None if j < 8 else (j - 8) * math.pi)
    )
    im.save(out / (name + ".png"))
    sheet.paste(
        im.resize((640, 360), Image.Resampling.LANCZOS), (j % 2 * 640, j // 2 * 360)
    )
sheet.save("out/contact.jpg", quality=94)
