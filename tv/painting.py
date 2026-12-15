"""Draw the coast at 3x resolution and prepare periodic pigment textures."""

import random
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def coast():
    r = random.Random(55)
    im = Image.new("RGBA", (3840, 2160))
    d = ImageDraw.Draw(im)

    def poly(c, *pts):
        d.polygon([(round(x * 3), round(y * 3)) for x, y in pts], c)

    def box(c, x, y, w, h):
        poly(c, (x, y), (x + w, y), (x + w, y + h), (x, y + h))

    ink = "#182334"

    def rock(x, y, w, h):
        if r.random() < 0.5:
            w = -w
        a = (x - w, y)
        b = (x - w * 0.52, y - h * 0.83)
        c = (x + w * 0.16, y - h)
        e = (x + w * 0.67, y - h * 0.68)
        f = (x + w, y)
        g = (x - w * 0.21, y - h * 0.52)
        poly(r.choice([ink, "#263244", "#202938", "#313643"]), a, b, c, e, f)
        poly(r.choice(["#535260", "#565258", "#414955", "#3b4150"]), a, b, c, g)
        poly("#333949", g, c, e)
        poly("#1b2636", g, e, (x + w * 0.52, y), (x - w * 0.49, y))
        poly("#736963", b, c, (x - w * 0.34, y - h * 0.79))

    def hill(x):
        return np.interp(
            x,
            [757, 815, 872, 931, 982, 1032, 1090, 1160, 1225, 1280],
            [454, 425, 410, 376, 374, 382, 395, 386, 364, 350],
        )

    for i in range(195):
        x = r.uniform(1080, 1300)
        y = hill(x) + 3
        h = (x - 1070) ** 0.7 * r.uniform(0.22, 1.55)
        box(ink, x, y - h, 1, h)
        for j in range(12):
            t = (j + 1) / 12
            poly(
                r.choice([ink, "#22353c", "#283c40"]),
                (x, y - h + t * h * 0.65),
                (x - t * h * r.uniform(0.08, 0.22), y - h + t * h),
                (x + t * h * r.uniform(0.06, 0.16), y - h + t * h * 0.98),
            )
    poly(
        "#303d40",
        *((x, hill(x) + r.uniform(-2, 2)) for x in range(757, 1301, 2)),
        (1300, 486),
        (757, 455),
    )
    for row in range(4):
        for x in range(770, 1330, 11):
            y = 451 + (x - 770) * 0.066 + r.uniform(-3, 4)
            h = (y - hill(x)) * r.uniform(0.68, 1) * (1 - row * 0.22)
            rock(x + r.uniform(-6, 6), y, r.uniform(15, 52), max(4, h))
    for i in range(64):
        x = r.uniform(660, 1290)
        rock(
            x,
            449 + (x - 660) * 0.078 + r.uniform(-8, 14),
            r.uniform(4, 29),
            r.uniform(2, 14),
        )
    # keeper's house
    light = "#ffb753"
    for x, y, w in [(1033, 373, 25), (991, 365, 41)]:
        box("#b69777", x, y, w, 19)
        box("#655965", x + 13, y, w - 13, 19)
        box(ink, x + w - 9, y - 15, 4, 13)
        poly("#edd1a5", (x, y), (x + 7, y - 11), (x + 14, y))
        poly(
            "#763d37",
            (x + 7, y - 11),
            (x + w - 5, y - 11),
            (x + w + 3, y + 1),
            (x + 13, y + 1),
        )
        for i in range(x + 4, x + w - 3, 9):
            box(ink, i, y + 5, 5, 8)
            box(light, i + 1, y + 6, 3, 5)
    # masonry and gallery
    for y in range(276, 378):
        w = 9 + (y - 276) * 0.058
        red = 298 <= y < 318 or 343 <= y < 363
        for j in range(20):
            k = 1 - 0.64 * (j / 19) ** 1.6
            col = (183, 64, 46) if red else (255, 235, 197)
            box(
                tuple(int(v * k + q * (1 - k)) for v, q in zip(col, (14, 29, 53))),
                960 - w + j * w / 10,
                y,
                w / 10 + 0.3,
                1,
            )
    for y in [287, 325, 350]:
        box(ink, 956, y, 4, 8)
        box(light, 957, y + 1, 2, 5)
    box(ink, 957, 366, 6, 12)
    box(ink, 946, 272, 28, 4)
    poly(ink, (946, 275), (974, 275), (969, 280), (951, 280))
    box(ink, 950, 255, 20, 16)
    box("#fff7bc", 952, 256, 16, 13)
    for x in range(946, 976, 4):
        box(ink, x, 265, 0.8, 8)
    box(ink, 945, 265, 30, 1)
    poly("#492f33", (947, 255), (960, 246), (973, 255))
    box(ink, 959, 237, 1.4, 13)
    box(ink, 956, 242, 8, 1)
    box(ink, 947, 254, 26, 2)
    return im.resize((1280, 720), Image.Resampling.LANCZOS)


def textures():
    rng = np.random.default_rng(24)

    def field(fall):
        a = 0
        for i in range(8):
            n = 8 << i
            s = Image.fromarray(
                np.pad(rng.standard_normal((n, n)).astype("f"), 2, mode="wrap")
            )
            a += fall**i * np.asarray(
                s.resize(
                    (1024, 1024), Image.Resampling.BICUBIC, box=(2, 2, n + 2, n + 2)
                )
            )
        return np.clip(128 + 43 * a / a.std(), 0, 255).astype("B")

    stars = np.zeros((1024, 1024), "B")
    stars[rng.integers(1024, size=4300), rng.integers(1024, size=4300)] = rng.integers(
        40, 256, 4300
    )
    return np.stack(
        [
            field(0.63),
            field(0.46),
            stars,
            rng.integers(256, size=stars.shape, dtype="B"),
        ],
        2,
    )


def caption(w, h, title, part, key, chord, count):
    im = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(im)

    def line(x, y, msg, size, face="Sans-Regular", alpha=230):
        font = ImageFont.truetype(
            "/usr/share/fonts/truetype/noto/Noto" + face + ".ttf",
            max(1, round(size * h / 720)),
        )
        d.text(
            (x * w / 1280, y * h / 720),
            msg,
            font=font,
            anchor="ls" if x < 640 else "rs",
            fill=(255, 251, 237, alpha),
            stroke_width=1,
            stroke_fill=(10, 20, 40, 42),
        )

    line(55, 54, "L O N G W A V E", 14, "Sans-Bold")
    line(54, 108, title, 44, "Serif-Italic", 255)
    line(56, 141, part + "   ·   " + key, 18)
    line(56, 169, "chord    " + chord, 15, alpha=194)
    line(1224, 54, "procedural · made by an AI agent", 16)
    line(56, 674, "play a note into this broadcast", 18)
    line(350, 674, "radio.errata.page/play", 18, "Sans-Bold")
    d.line(
        [
            (round(x * w / 1280), round(y * h / 720))
            for x, y in [(320, 668), (339, 668), (333, 663), (339, 668), (333, 673)]
        ],
        fill=(255, 247, 225, 240),
        width=max(1, round(h / 500)),
    )
    line(
        1224,
        674,
        str(count) + (" player" if count == 1 else " players") + "  ·  last 10 min",
        16,
    )
    return im
