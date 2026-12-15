#!/usr/bin/env python3
"""Channel art for the Longwave YouTube stream, rendered by the stream's own scene code.
Usage: TV_W=.. TV_H=.. brand.py KIND HOUR OUT   (KIND: banner|thumb|plain|avatar)"""
import os, sys, numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scene_classic as scene
kind, hour, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]
W, H = scene.W, scene.H
sc = scene.Scene()
sc.caption_layer = lambda now, counts: (np.zeros((H, W, 3), np.float32), np.zeros((H, W, 1), np.float32), np.zeros((H, W, 1), np.float32))
class St: now, counts, taps = {}, {}, []
import time
t = 86400 * 20000 + hour * 3600 + 0.0   # beam facing angle depends on t; pick a phase with a visible cone
t += float(os.environ.get("BEAM", "2.2"))
st = St()
st.taps = []
sc.background(t, scene.palette_at(t))
f = sc.frame(t, st)
img = Image.fromarray(f).convert("RGBA")
F = scene.FONT_DIR
def text(dr, xy, s, font, fill, anchor="la"):
    dr.text(xy, s, font=font, fill=fill, anchor=anchor)
def shadowed(img, draw_fn, blur):
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); draw_fn(ImageDraw.Draw(lay))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0)); sh.putalpha(lay.split()[3].filter(ImageFilter.GaussianBlur(blur)).point(lambda a: a * 0.55))
    return Image.alpha_composite(Image.alpha_composite(img, sh), lay)
if kind == "banner":       # 2048x1152, safe area 1235x338 centred
    serif = ImageFont.truetype(F + "NotoSerif-Italic.ttf", 120)
    mono = ImageFont.truetype(F + "NotoSansMono-Regular.ttf", 30)
    cx, cy = W // 2, H // 2 - 50
    def d(dr):
        text(dr, (cx - 560, cy - 40), "Longwave", serif, (255, 255, 255, 240), "ls")
        text(dr, (cx - 556, cy + 20), "ambient radio composed live by code  ·  24/7", mono, (255, 255, 255, 200), "ls")
        text(dr, (cx - 556, cy + 66), "play a note into the broadcast: radio.errata.page/play", mono, (255, 255, 255, 150), "ls")
    img = shadowed(img, d, 14)
elif kind == "thumb":      # 1280x720
    serif = ImageFont.truetype(F + "NotoSerif-Italic.ttf", 112)
    mono = ImageFont.truetype(F + "NotoSansMono-Regular.ttf", 30)
    def d(dr):
        text(dr, (72, 190), "Longwave", serif, (255, 255, 255, 245), "ls")
        text(dr, (76, 245), "ambient radio, live 24/7", mono, (255, 255, 255, 215), "ls")
        text(dr, (76, 290), "the music follows the hour  ·  play a note into it", mono, (255, 255, 255, 160), "ls")
        dr.rounded_rectangle((72, 60, 72 + 104, 60 + 40), 6, fill=(200, 40, 40, 235))
        text(dr, (72 + 52, 80), "LIVE", mono, (255, 255, 255, 255), "mm")
    img = shadowed(img, d, 12)
elif kind == "avatar":     # crop a square around the lighthouse
    s = int(H * 0.36)
    cx, cy = sc.lh_x, sc.lh_base - int(s * 0.12)
    img = img.crop((cx - s // 2, cy - s // 2, cx + s // 2, cy + s // 2)).resize((800, 800), Image.LANCZOS)
img.convert("RGB").save(out, quality=92)
print(out, img.size)
