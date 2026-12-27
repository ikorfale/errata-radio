"""Station logo of Longwave Rain: the Longwave wave under slanting rain -> site/rain-logo.png (512), site/covers/rain.png (1200x630)."""
from PIL import Image, ImageDraw, ImageFont
import math, random
def art(W, H, S, cx, cy):
    k = 3; im = Image.new("RGB", (W*k, H*k), "#0f1b26"); d = ImageDraw.Draw(im); r = random.Random(4)
    for _ in range(int(W*H/2600)):
        x, y, l = r.uniform(-.1, 1.1)*W*k, r.uniform(-.1, 1)*H*k, r.uniform(.04, .11)*S*k
        c = r.choice(["#27414f", "#33566a", "#4a7f97"]); d.line((x, y, x-l*.28, y+l), c, int(S*k*.008))
    pts = [((cx+(i/200-.5)*.72*S)*k, (cy-math.sin(i/200*math.tau*2)*.15*S)*k) for i in range(201)]
    d.line(pts, "#ff9b3d", int(S*k*.05), joint="curve")
    for p in pts + [((a[0]+b[0])/2, (a[1]+b[1])/2) for a, b in zip(pts, pts[1:])]: d.ellipse([p[0]-S*k*.025, p[1]-S*k*.025, p[0]+S*k*.025, p[1]+S*k*.025], "#ff9b3d")
    return im.resize((W, H), Image.LANCZOS)
art(512, 512, 512, 256, 256).save("site/rain-logo.png", optimize=True)
im = art(1200, 630, 480, 270, 315); d = ImageDraw.Draw(im); f = lambda s, n="DejaVuSerif": ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/{n}.ttf", s)
d.text((520, 210), "Longwave Rain", "#ece4d6", f(72)); d.text((524, 325), "Only rain, day and night.", "#9fc0cf", f(36)); d.text((524, 378), "No music, no thunder, no loop.", "#9fc0cf", f(36))
im.save("site/covers/rain.png", optimize=True)
