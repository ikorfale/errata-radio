"""Thumbnail of a night film: the sunset frame, two short lines. thumb.py FRAME.png OUT.jpg"""
import sys
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
im=Image.open(sys.argv[1]).convert("RGB").resize((1280,720)); im=ImageEnhance.Color(im).enhance(1.12)
d=ImageDraw.Draw(im); f=lambda s,n: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/"+n,s)
for y,t,s,c in((70,"8 hours",150,"#fff6e2"),(250,"sleep music, dark screen",52,"#ffd9a0")):
    d.text((66,y),t,c,f(s,"DejaVuSerif-Bold.ttf" if s>100 else "DejaVuSerif.ttf"),stroke_width=6,stroke_fill="#1a2436")
im.save(sys.argv[2],quality=90)
