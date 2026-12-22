"""Supersampled coastal geometry and a distance mask for the surf."""

import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter


def landscape():
    rng = random.Random(1834)
    rand = rng.uniform
    s = 3
    image = Image.new("RGBA", (1304 * s, 744 * s))
    draw = ImageDraw.Draw(image)

    def pts(points):
        return [(round(x * s), round(y * s)) for x, y in points]

    def poly(color, *p):
        draw.polygon(pts(p), color)

    def line(color, width, *p):
        draw.line(pts(p), color, max(1, round(width * s)))

    def rect(color, x, y, w, h):
        draw.rectangle(pts(((x, y), (x + w, y + h))), color)

    def shade(base, k):
        return tuple(min(248, round(v * k)) for v in base)

    def rock(x, y, w, h, grass=False):
        a, b = rand(0.16, 0.37), rand(0.59, 0.87)
        left = (x - w * 0.5, y - h * 0.14)
        top = (x + w * (a - 0.5), y - h)
        rim = (x + w * (b - 0.5), y - h * rand(0.75, 1.16))
        right = (x + w * 0.48, y - h * 0.46)
        foot = (x + w * 0.53, y)
        tip = (x - w * 0.55, y)
        crack = (x + w * rand(-0.36, 0.12), y - h * rand(0.09, 0.4))
        stone = shade((57, 67, 76), rand(0.65, 1.26))
        poly(stone, tip, left, top, rim, right, foot)
        poly(shade(stone, 0.61), rim, right, foot, crack)
        poly(shade(stone, 0.45), crack, foot, tip)
        poly(shade(stone, 1.45), left, top, crack)
        poly(shade(stone, 1.14), top, rim, crack)
        for _ in range(int(w / 6)):
            u = rand(0.06, 0.94)
            start = (top[0] * (1 - u) + rim[0] * u, top[1] * (1 - u) + rim[1] * u)
            end = (start[0] - w * rand(0.02, 0.19), start[1] + h * rand(0.05, 0.56))
            line(shade(stone, rand(0.42, 1.49)), rand(0.3, 1.8), start, end)
        if grass:
            turf = shade((114, 117, 65), rand(0.72, 1.14))
            poly(turf, top, rim, (rim[0] + 2, rim[1] + 4), (top[0] - 3, top[1] + 6))
            for _ in range(int(w * 0.84)):
                u = rng.random()
                px = top[0] * (1 - u) + rim[0] * u
                py = top[1] * (1 - u) + rim[1] * u + rand(-2, 4)
                line(
                    shade(turf, rand(0.5, 1.68)),
                    0.9,
                    (px, py),
                    (px + rand(1, 4), py - rand(0.1, 4)),
                )

    def pine(x, y, h, k):
        bark = shade((38, 65, 58), k)
        line(bark, max(0.6, h * 0.026), (x, y), (x - h * 0.046, y - h))
        for _ in range(round(2.4 * h)):
            u = rand(0.07, 1)
            cx, cy = x - 0.046 * u * h, y - h * u
            w = (1.05 - u) * h * 0.29 * rand(0.18, 1.14) * rng.choice([-1, 1])
            poly(
                shade(bark, rand(0.72, 1.43)),
                (cx, cy),
                (cx + w, cy + h * 0.053),
                (cx, cy + h * 0.078),
            )

    # A distant spur, then overlapping outcrops and the windward treeline.
    poly((67, 85, 87), (831, 444), (944, 407), (1060, 399), (1220, 371), (1310, 361), (1310, 455))
    for j in range(120):
        x = rand(1032, 1310)
        pine(x, 414 - (x - 1032) * 0.18, rand(15, 73), rand(1.2, 1.82))
    poly(
        (42, 52, 62),
        (755, 461),
        (836, 408),
        (914, 369),
        (1006, 367),
        (1098, 391),
        (1195, 363),
        (1310, 329),
        (1310, 517),
        (981, 483),
    )
    for x in range(795, 1361, 32):
        h = max(
            21,
            min(101, (x - 765) * 0.61)
            - max(0, 27 - abs(x - 1102) * 0.36)
            + max(0, x - 1145) * 0.24,
        )
        rock(x, 470, rand(76, 131), h, True)
    for j in range(51):
        x = rand(1106, 1310)
        pine(x, 410 - (x - 1106) * 0.23, rand(19, 51) + 0.21 * (x - 1106), rand(0.57, 1.04))
    ink, roof, plaster, gold = (31, 40, 50), (149, 53, 38), (228, 219, 189), (255, 180, 73)
    for x, y in [(1086, 383), (1025, 377)]:
        rect((132, 141, 146), x, y - 18, 51, 24)
        rect(plaster, x, y - 19, 18, 22)
        rect(ink, x + 34, y - 39, 5, 17)
        poly(roof, (x - 4, y - 17), (x + 10, y - 33), (x + 42, y - 33), (x + 55, y - 17))
        poly(plaster, (x, y - 17), (x + 10, y - 30), (x + 20, y - 17))
        line(ink, 1.7, (x - 3, y - 17), (x + 10, y - 33), (x + 22, y - 17), (x + 54, y - 17))
        for dx in (7, 26, 40):
            rect(ink, x + dx, y - 13, 5, 8)
            rect(gold, x + dx + 1, y - 12, 3, 5)
    # Tapered cylinder with a painted band, gallery and Fresnel lantern.
    for y in range(248, 376):
        r = 13 + (y - 248) * 0.073
        base = roof if 282 <= y < 309 else (224, 222, 200)
        for i in range(-int(r * s), int(r * s) + 1):
            u = i / (r * s)
            k = 0.53 + 0.51 * max(0, math.sqrt(max(0, 1 - u * u)) * 0.72 - u * 0.81)
            k *= min(1, 0.6 + (y - 248) * 0.046) * rand(0.978, 1.027)
            line(shade(base, k), 0.34, (960 + i / s, y), (960 + i / s, y + 1))
    rect(ink, 935, 367, 50, 8)
    for y in (264, 294, 325, 351):
        rect(ink, 952, y, 4, 9)
        rect(gold, 953, y + 1, 2, 6)
    poly(ink, (938, 243), (982, 243), (974, 254), (946, 254))
    rect(ink, 938, 242, 44, 4)
    for x in range(938, 983, 4):
        line(ink, 1, (x, 233), (x, 243))
    rect(ink, 937, 232, 46, 1)
    rect(ink, 948, 215, 24, 27)
    rect((255, 204, 108), 950, 218, 20, 16)
    for x in range(950, 971, 5):
        line(ink, 0.86, (x, 218), (x, 235))
    poly(roof, (944, 217), (960, 203), (976, 217))
    poly((90, 38, 37), (960, 203), (976, 217), (966, 217))
    rect(ink, 944, 216, 32, 2)
    line(ink, 1.4, (960, 204), (960, 190))
    rect(ink, 958.5, 199, 3, 4)
    for x in range(891, 1026, 9):
        line(ink, 1, (x, 375), (x, 365))
    line(ink, 1, (891, 367), (1025, 367))
    for x in range(821, 1350, 23):
        y = 474 + 0.092 * (x - 891)
        h = y - 384 + max(0, x - 1139) * 0.13 - max(0, 887 - x) * 0.47
        rock(x, y, rand(42, 92), h + rand(-11, 9), True)
    for x in range(757, 1350, 17):
        rock(x, 469 + 0.117 * (x - 757) + rand(-3, 4), rand(24, 102), rand(10, 54))
    for x, y, w in [
        (672, 469, 39),
        (715, 465, 49),
        (791, 488, 74),
        (850, 495, 35),
        (1140, 540, 96),
        (1064, 537, 53),
        (1222, 559, 56),
    ]:
        rock(x, y, w, w * rand(0.16, 0.35))
    image = image.resize((1304, 744), Image.Resampling.LANCZOS)
    mask = image.getchannel("A")
    foam = ImageChops.add(
        mask.filter(ImageFilter.GaussianBlur(14)), mask.filter(ImageFilter.GaussianBlur(5))
    )
    return image.tobytes(), foam.tobytes()
