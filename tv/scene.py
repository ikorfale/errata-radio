"""Longwave live seascape. The first framebuffer row is the top of the broadcast."""

import os

os.environ["LP_NUM_THREADS"] = "3"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
import time
import math
import sys
from pathlib import Path
import numpy as np
import scene_classic as old
from scene_classic import W, H, FPS, TIME_SHIFT, DURATION, RadioState
from painting import coast, textures, caption

# zenith, horizon, sea, illuminant, celestial height, darkness, rain, aurora
looks = [
    ("07102d", "365678", "091835", "93bdfa", 160, 1, 0, 1),
    ("191c4c", "e18d91", "282646", "b8b8e1", 207, 1, 0, 0),
    ("365080", "ffa573", "403955", "ffab54", 375, 0, 0, 0),
    ("285f90", "ffdfb6", "14506a", "ffe3a5", 220, 0, 0, 0),
    ("11538a", "b9e6ec", "074766", "fff6df", 100, 0, 0, 0),
    ("405a85", "ffc28a", "20455d", "ffcc88", 226, 0, 0, 0),
    ("382754", "fa7153", "322343", "ff822e", 392, 0, 0, 0),
    ("090f22", "536283", "0b1a30", "91accb", 180, 1, 1, 0),
]


def look(i):
    return np.array(
        [v for s in looks[i][:4] for v in bytes.fromhex(s)] + list(looks[i][4:]), float
    )


def context():
    import moderngl

    return moderngl.create_standalone_context(backend="egl")


class Scene:
    def __init__(self, ctx):
        self.ctx = ctx
        self.fb = ctx.simple_framebuffer((W, H))
        self.small = ctx.framebuffer(
            [ctx.texture((min(W, 800), min(H, 450)), 4, dtype="f2")]
        )
        self.small.color_attachments[0].use(3)
        vertex = """#version 330
        void main(){gl_Position=vec4((gl_VertexID==1)?3.:-1.,(gl_VertexID==2)?3.:-1.,0,1);}"""

        def program(file):
            return ctx.program(
                vertex_shader=vertex,
                fragment_shader=Path(__file__).with_name(file).read_text(),
            )

        self.p = program("sea.frag")
        self.finish = program("finish.frag")
        self.final = ctx.vertex_array(self.finish, [])
        self.finish["base"] = 3
        self.finish["size"] = (W, H)
        self.va = ctx.vertex_array(self.p, [])
        self.tex = []
        for i, (name, size, data) in enumerate(
            [
                ("paper", (1024, 1024), textures().tobytes()),
                ("land", (1280, 720), coast().tobytes()),
                ("letters", (W, H), None),
            ]
        ):
            tex = ctx.texture(size, 4, data)
            tex.repeat_x = tex.repeat_y = i == 0
            if i == 0:
                tex.build_mipmaps()
            tex.use(i)
            self.tex.append(tex)
            if name in self.p:
                self.p[name] = i
            if name in self.finish:
                self.finish[name] = i
        self.p["size"] = self.small.size
        self.key = None
        self.energy = 0.5

    def frame(self, utc, st, elapsed, phase=None, static=False):
        p = self.p
        hour = utc % 86400 / 3600
        i = int(hour / 3)
        k = max(0.0, hour % 3 - 2)
        k = k * k * (3 - 2 * k)
        a = look(i) * (1 - k) + look((i + 1) % 8) * k
        for j, name in enumerate(("top", "low", "water", "light")):
            p[name] = tuple(a[j * 3 : j * 3 + 3] / 255)
        p["orb"] = (460 + 115 * math.sin(math.tau * (hour - 12) / 24), a[12])
        p["night"], p["rain"], p["polar"] = a[13:]
        p["phase"] = (
            phase
            if phase is not None
            else math.tau * ((utc - 947182440) / 2551442.9 % 1)
        )
        p["t"] = (elapsed + 15) % 10000
        p["drift"] = 0 if static else 1
        n = st.now
        self.energy += (float(n.get("brightness", 0.5)) - self.energy) * (
            1 - math.exp(-0.3 / FPS)
        )
        p["music"] = self.energy + 0.14 * math.sin(elapsed * 0.39)
        fake = os.getenv("TV_FAKE_TAPS") == "1"
        hits = [
            (1280 * x, 500 + 164 * (1 - y), utc - TIME_SHIFT - at)
            for at, x, y in st.taps[-40:]
        ]
        if fake:
            hits = [
                (
                    100 + 1070 * (j * 0.618 % 1),
                    510 + 129 * (j * 0.39 % 1),
                    elapsed - 1 - j * 1.22,
                )
                for j in range(20)
            ]
        hits = [v for v in hits if 0 <= v[2] < 10]
        p["count"] = len(hits)
        if hits:
            p["taps"].write(
                np.array(hits + [(0, 0, 0)] * (40 - len(hits)), "f").tobytes()
            )
        part = [
            "Deep Night",
            "Before Dawn",
            "Dawn",
            "Morning",
            "Noon",
            "Afternoon",
            "Dusk",
            "Night Rain",
        ][i]
        key = (
            n.get("movement", "Longwave"),
            part if TIME_SHIFT else n.get("daypart_title", part),
            n.get("key", ""),
            "   ".join(n.get("chord", [])),
            st.counts.get("players_10min", 0),
        )
        if key != self.key:
            self.tex[2].write(caption(W, H, *key).tobytes())
            self.key = key
        self.small.use()
        self.va.render(vertices=3)
        self.fb.use()
        for name in ("top", "night", "music", "drift", "t", "light"):
            if name in self.finish:
                self.finish[name] = p[name].value
        self.final.render(vertices=3)
        return self.fb.read(components=3, alignment=1)


def main():
    try:
        ctx = context()
    except Exception as e:
        print("Using classic renderer:", e, file=sys.stderr)
        return old.main()
    st = RadioState()
    st.start()
    sc = Scene(ctx)
    sc.frame(time.time() + TIME_SHIFT, st, 0)
    start = time.monotonic()
    epoch = time.time() + TIME_SHIFT
    n = repeats = 0
    while not DURATION or n < round(DURATION * FPS):
        due = start + n / FPS
        if n and time.monotonic() > due + 2 / FPS:
            repeats += 1
        else:
            frame = sc.frame(epoch + n / FPS, st, n / FPS)
        time.sleep(max(0, due + 1 / FPS - time.monotonic()))
        sys.stdout.buffer.write(frame)
        n += 1
    sys.stdout.buffer.flush()
    duration = time.monotonic() - start
    print(
        f"{n} frames in {duration:.3f}s, {(n - repeats) / duration:.3f} rendered fps, {repeats} repeats",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
