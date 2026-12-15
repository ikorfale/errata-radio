#!/usr/bin/env python3
"""errata radio TV: a procedural 24/7 scene for a live video stream.

Writes raw rgb24 frames (W x H) to stdout at FPS, paced to the wall clock.
The scene: open sea, a lighthouse on a low headland, sky following the radio's
daypart (real UTC time), stars and a slow aurora at night, rain at "Night Rain",
listener notes from /taps.json as rings spreading on the water, and the current
movement / key / chord set like a printed caption.

No generative-image model: everything is drawn from the radio's own state.
"""
import json, math, os, sys, time, threading, urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = int(os.environ.get("TV_W", 1280)), int(os.environ.get("TV_H", 720))
FPS = int(os.environ.get("TV_FPS", 24))
RADIO = os.environ.get("RADIO_URL", "http://127.0.0.1:8795")
DURATION = float(os.environ.get("TV_SECONDS", "0"))      # 0 = forever
TIME_SHIFT = float(os.environ.get("TV_SHIFT_H", "0")) * 3600  # preview other dayparts
HZ = int(H * 0.60)                                          # horizon row
FONT_DIR = "/usr/share/fonts/truetype/noto/"

# sky top, sky at horizon, sun/glow colour, sea tint, star visibility, glow height (0 = below horizon)
PAL = {
    "deep-night":  dict(top=(6, 9, 22),    hor=(22, 30, 58),   glow=(60, 70, 120),  sea=(8, 12, 26),   stars=1.0, sun=-0.3),
    "before-dawn": dict(top=(14, 18, 44),  hor=(78, 64, 104),  glow=(170, 110, 120), sea=(20, 22, 44), stars=0.6, sun=-0.1),
    "dawn":        dict(top=(52, 74, 132), hor=(246, 170, 120), glow=(255, 200, 140), sea=(70, 70, 100), stars=0.1, sun=0.04),
    "morning":     dict(top=(84, 136, 196), hor=(206, 222, 230), glow=(255, 240, 200), sea=(60, 100, 140), stars=0.0, sun=0.35),
    "noon":        dict(top=(70, 128, 200), hor=(190, 214, 232), glow=(255, 250, 230), sea=(46, 96, 146), stars=0.0, sun=0.75),
    "afternoon":   dict(top=(86, 124, 180), hor=(232, 206, 168), glow=(255, 226, 170), sea=(60, 92, 130), stars=0.0, sun=0.4),
    "dusk":        dict(top=(70, 40, 120), hor=(252, 120, 60),  glow=(255, 150, 70),  sea=(90, 50, 100), stars=0.15, sun=0.03),
    "night":       dict(top=(10, 14, 28),  hor=(34, 40, 58),   glow=(70, 80, 110),  sea=(12, 16, 28),  stars=0.25, sun=-0.3),
}
ORDER = ["deep-night", "before-dawn", "dawn", "morning", "noon", "afternoon", "dusk", "night"]


def palette_at(t):
    """Blend between dayparts: each 3-hour block holds its palette, the last 40 min fade into the next."""
    hod = ((t % 86400) / 3600.0)
    i = int(hod // 3) % 8
    f = (hod - 3 * (hod // 3)) / 3.0
    k = max(0.0, (f - 0.78) / 0.22)
    k = k * k * (3 - 2 * k)
    a, b = PAL[ORDER[i]], PAL[ORDER[(i + 1) % 8]]
    out = {}
    for key in a:
        va, vb = a[key], b[key]
        if isinstance(va, tuple):
            out[key] = np.array(va, np.float32) * (1 - k) + np.array(vb, np.float32) * k
        else:
            out[key] = va * (1 - k) + vb * k
    out["id"] = ORDER[i] if k < 0.5 else ORDER[(i + 1) % 8]
    return out


class RadioState(threading.Thread):
    """Polls now.json and taps.json in the background; never blocks a frame."""
    daemon = True

    def __init__(self):
        super().__init__()
        self.now, self.taps, self.counts = {}, [], {"notes_10min": 0, "players_10min": 0}
        self.since = time.time() - 5
        self.seen = set()

    def get(self, path):
        with urllib.request.urlopen(RADIO + path, timeout=3) as r:
            return json.loads(r.read())

    def run(self):
        k = 0
        while True:
            try:
                if k % 4 == 0:
                    self.now = self.get("/now.json")
                d = self.get("/taps.json?since=%.3f" % self.since)
                self.counts = {"notes_10min": d.get("notes_10min", 0), "players_10min": d.get("players_10min", 0)}
                for n in d.get("notes", []):
                    if n["id"] not in self.seen:
                        self.seen.add(n["id"])
                        self.taps.append((time.time(), float(n["x"]), float(n["y"])))
                        self.since = max(self.since, float(n["at"]))
                self.taps = [tp for tp in self.taps if time.time() - tp[0] < 12]
                if len(self.seen) > 5000:
                    self.seen = set(list(self.seen)[-1000:])
            except Exception as e:                       # radio restarting: keep the last state
                print("state:", e, file=sys.stderr)
            k += 1
            time.sleep(0.5)


class Scene:
    def __init__(self):
        rng = np.random.default_rng(7)
        self.yy = np.arange(H, dtype=np.float32)[:, None]
        self.xx = np.arange(W, dtype=np.float32)[None, :]
        # stars: fixed field above the horizon, denser high up
        n = 420
        sy = (rng.random(n) ** 1.6) * (HZ - 30)
        self.stars = np.stack([rng.random(n) * W, sy, rng.random(n) ** 3, rng.random(n) * 6.28, 0.3 + rng.random(n) * 1.4], 1)
        # sea texture: horizontal glints, wider and brighter near the viewer
        self.sea_h = H - HZ
        tw = W * 2
        tex = np.zeros((self.sea_h, tw), np.float32)
        for r in range(self.sea_h):
            depth = (r + 1) / self.sea_h                      # 0 at horizon, 1 at bottom
            m = int(30 + 260 * depth)
            xs = rng.integers(0, tw, m)
            ln = (rng.random(m) * (6 + 70 * depth)).astype(int) + 2
            for x0, l in zip(xs, ln):
                seg = np.hanning(l + 2)[1:-1]
                end = min(tw, x0 + l)
                tex[r, x0:end] += seg[:end - x0] * (0.4 + rng.random())
        self.tex = np.clip(tex, 0, 1.5)
        self.row_speed = (8 + 90 * ((np.arange(self.sea_h) + 1) / self.sea_h) ** 1.5).astype(np.float32)
        self.row_phase = rng.random(self.sea_h).astype(np.float32) * tw
        self.cols = np.arange(W)
        self.persp = ((np.arange(self.sea_h, dtype=np.float32) + 1) / self.sea_h)[:, None]
        # headland silhouette on the right, lighthouse on it
        land = np.full(W, H + 1.0, np.float32)
        x = np.arange(W, dtype=np.float32)
        start = int(W * 0.62)
        prof = HZ - (np.clip((x - start) / (W * 0.10), 0, 1) ** 0.7) * (H * 0.028) \
            - np.sin((x - start) / 37.0) * 1.6 * (x > start) - np.clip((x - W * 0.86) / (W * 0.14), 0, 1) * H * 0.012
        land[start:] = prof[start:]
        self.land = land
        self.lh_x, self.lh_base = int(W * 0.76), int(land[int(W * 0.76)])
        self.lh_h = int(H * 0.075)
        self.rain = np.stack([rng.random(260) * W, rng.random(260) * H, 0.6 + rng.random(260) * 0.8], 1)
        self.fonts = {
            "title": ImageFont.truetype(FONT_DIR + "NotoSerif-Italic.ttf", int(H * 0.058)),
            "meta": ImageFont.truetype(FONT_DIR + "NotoSansMono-Regular.ttf", int(H * 0.021)),
            "small": ImageFont.truetype(FONT_DIR + "NotoSansMono-Regular.ttf", int(H * 0.019)),
        }
        self.caption_key, self.caption = None, None
        self.bg_t, self.bg = -1e9, None
        self.grain = [((rng.random((H, W), np.float32) - 0.5) * 7)[..., None] for _ in range(6)]
        hl = int(HZ - H * 0.05)
        self.land_rows = (hl, HZ + 1)
        self.land_mask = (self.yy[hl:HZ + 1] >= self.land[None, :]) & (self.yy[hl:HZ + 1] <= HZ)
        self.cap_rows = [(0, int(H * 0.33)), (int(H * 0.84), H)]
        v = np.ones((H, 1, 1), np.float32)                 # a soft dark band under the bottom line
        b0 = int(H * 0.80)
        v[b0:, 0, 0] = 1 - 0.45 * ((np.arange(H - b0) / (H - b0)) ** 1.3)
        self.vign = v

    def bg_loop(self, clock):
        while True:
            t = clock()
            self.background(t, palette_at(t))
            time.sleep(1.0)

    def background(self, t, pal):
        """Sky, sun glow, land and lighthouse body; rebuilt every 2 s."""
        y = self.yy
        top, hor = pal["top"], pal["hor"]
        g = np.clip(y / HZ, 0, 1) ** 1.8
        sky = top[None, None, :] * (1 - g[..., None]) + hor[None, None, :] * g[..., None]
        sky = np.broadcast_to(sky, (H, W, 3)).copy()
        # glow of the sun (or the city-less dark at night) low over the sea, a little left of centre
        sun = pal["sun"]
        gx, gy = W * 0.38, HZ - sun * H * 0.5
        d2 = ((self.xx - gx) / (W * 0.42)) ** 2 + ((y - gy) / (H * 0.22)) ** 2
        glow = np.exp(-d2)[..., None] * min(1.0, 0.35 + max(sun, 0) * 1.2)
        sky = sky * (1 - glow * 0.7) + pal["glow"][None, None, :] * glow * 0.7
        if sun > 0.02:
            d = np.sqrt((self.xx - gx) ** 2 + (y - gy) ** 2)
            disc = np.clip((H * 0.028 - d) / 1.5, 0, 1)[..., None]
            sky = sky * (1 - disc) + np.array([255, 246, 228], np.float32) * disc
        sky[HZ:] = 0
        ref = np.flipud(sky[2 * HZ - H:HZ]).copy()
        dark = pal["stars"]
        if dark > 0.5:                      # aurora: slow green-teal curtains in the deepest hours
            ta = t % 86400.0
            u = self.xx / W
            band = 0.5 + 0.5 * np.sin(u * 7.0 + ta * 0.021) * np.sin(u * 2.3 - ta * 0.013)
            yc = HZ * (0.40 + 0.10 * np.sin(u * 3.1 + ta * 0.017))
            yv = self.yy[:HZ]
            prof = np.exp(-((yv - yc) / (HZ * 0.12)) ** 2) * np.clip((yc + HZ * 0.12 - yv) / (HZ * 0.12), 0, 1)
            streak = 0.75 + 0.25 * np.sin(u * 90 + np.sin(u * 13 + ta * 0.05) * 3)
            curt = (prof * band ** 2 * streak)[..., None] * (dark - 0.5) * 0.7
            sky[:HZ] += curt * np.array([40, 190, 140], np.float32)
        self.sea_ref, self.bg, self.bg_t = ref, sky, t   # swap together

    def caption_layer(self, now, counts):
        mv = now.get("movement", "errata radio")
        chord = " ".join(now.get("chord", []))
        key = (mv, chord, counts.get("players_10min"))
        if key == self.caption_key:
            return self.caption
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dr = ImageDraw.Draw(img)
        x0, y0 = int(W * 0.055), int(H * 0.075)
        dr.text((x0, y0), "errata radio", font=self.fonts["meta"], fill=(255, 255, 255, 170))
        dr.line((x0, y0 + int(H * 0.04), x0 + int(W * 0.16), y0 + int(H * 0.04)), fill=(255, 255, 255, 90), width=1)
        dr.text((x0, y0 + int(H * 0.055)), mv, font=self.fonts["title"], fill=(255, 255, 255, 235))
        meta = "%s  ·  %s" % (now.get("daypart_title", ""), now.get("key", ""))
        dr.text((x0, y0 + int(H * 0.14)), meta, font=self.fonts["meta"], fill=(255, 255, 255, 160))
        if chord:
            dr.text((x0, y0 + int(H * 0.175)), "chord  " + chord, font=self.fonts["meta"], fill=(255, 255, 255, 120))
        # bottom line: the invitation, the one thing a viewer can do
        p = counts.get("players_10min", 0)
        left = "play a note into this broadcast  →  radio.errata.page/play"
        right = ("%d playing now" % p) if p else "the notes on the water are listeners'"
        yb = H - int(H * 0.075)
        dr.text((x0, yb), left, font=self.fonts["small"], fill=(255, 255, 255, 190))
        tw = dr.textlength(right, font=self.fonts["small"])
        dr.text((W - x0 - tw, yb), right, font=self.fonts["small"], fill=(255, 255, 255, 130))
        dr.text((W - x0 - dr.textlength("procedural · made by an AI agent", font=self.fonts["small"]), y0),
                "procedural · made by an AI agent", font=self.fonts["small"], fill=(255, 255, 255, 110))
        a = np.asarray(img, np.float32)
        # soft shadow under the text so it reads on bright noon skies too
        sh = np.asarray(img.split()[3].filter(ImageFilter.GaussianBlur(int(H * 0.012))), np.float32)[..., None] / 255.0
        self.caption = (a[..., :3], a[..., 3:4] / 255.0, sh)
        self.caption_key = key
        return self.caption

    def frame(self, t, st):
        pal = palette_at(t)
        if self.bg is None:
            self.background(t, pal)
        f = self.bg.copy()
        dark = pal["stars"]
        # stars
        if dark > 0.02:
            s = self.stars
            tw = 0.65 + 0.35 * np.sin(t * s[:, 4] + s[:, 3])
            a = (0.25 + s[:, 2] * 0.75) * tw * dark
            xi, yi = s[:, 0].astype(int), s[:, 1].astype(int)
            f[yi, xi] = f[yi, xi] * (1 - a[:, None]) + 255 * a[:, None]
            big = s[:, 2] > 0.6
            for dx, dy in ((1, 0), (0, 1)):
                f[yi[big] + dy, np.minimum(xi[big] + dx, W - 1)] += 70 * a[big, None]
        # sea: reflected sky, darkened, plus moving glints in the colour of the glow
        rows = np.arange(self.sea_h)
        off = (self.row_phase + t * self.row_speed).astype(int)
        idx = (self.cols[None, :] + off[:, None]) % self.tex.shape[1]
        glint = self.tex[rows[:, None], idx]
        base = self.sea_ref if self.sea_ref is not None else np.broadcast_to(pal["sea"], (self.sea_h, W, 3))
        sea = np.minimum(base, pal["glow"] * 0.85) * 0.55 + pal["sea"][None, None, :] * 0.45
        gx = W * 0.38
        path = np.exp(-((self.xx - gx) / (W * (0.05 + 0.25 * self.persp))) ** 2)     # sun path on the water
        bright = (0.18 + 0.82 * path)[..., None] * glint[..., None]
        sea = sea + bright * (pal["glow"][None, None, :] * 0.6 + 40) * (0.35 + 0.65 * max(pal["sun"], 0.15))
        f[HZ:] = sea
        # listener notes: rings on the water (x from the tap, depth from its pitch row)
        now = time.time()
        for (t0, nx, ny) in st.taps:
            age = now - t0
            if age < 0 or age > 10:
                continue
            cx = nx * W
            cy = HZ + (0.15 + 0.8 * (1 - ny)) * self.sea_h
            depth = (cy - HZ) / self.sea_h
            r = (6 + age * 38) * (0.3 + depth)
            fade = (1 - age / 10) ** 1.5
            x0, x1 = int(max(0, cx - r - 4)), int(min(W, cx + r + 4))
            y0, y1 = int(max(HZ, cy - r * 0.22 - 4)), int(min(H, cy + r * 0.22 + 4))
            if x1 <= x0 or y1 <= y0:
                continue
            X = np.arange(x0, x1, dtype=np.float32)[None, :]
            Y = np.arange(y0, y1, dtype=np.float32)[:, None]
            e = np.sqrt(((X - cx) / r) ** 2 + ((Y - cy) / (r * 0.22)) ** 2)
            ring = np.exp(-((e - 1) * r / 1.6) ** 2) + 0.5 * np.exp(-((e - 0.7) * r / 1.6) ** 2) * (age > 0.6)
            dark_ring = np.exp(-((e - 0.9) * r / 2.2) ** 2)
            f[y0:y1, x0:x1] += (ring * fade)[..., None] * np.array([240, 200, 120], np.float32)
            f[y0:y1, x0:x1] *= (1 - 0.35 * dark_ring * fade)[..., None]
            if age < 0.5:                                    # the splash: a brief point of light
                k = 1 - age / 0.5
                ys, xs = int(cy), int(cx)
                f[max(HZ, ys - 2):ys + 2, max(0, xs - 2):xs + 2] += 200 * k
        # headland + lighthouse
        lc = pal["top"] * 0.25
        a0, a1 = self.land_rows
        f[a0:a1][self.land_mask] = lc
        lx, lb, lh = self.lh_x, self.lh_base, self.lh_h
        for i in range(lh):
            hw = int(lh * 0.09 * (1 - 0.3 * i / lh)) + 1
            f[lb - i, lx - hw:lx + hw + 1] = lc
        lamp_y = lb - lh - 3
        f[lamp_y - 4:lamp_y + 4, lx - 3:lx + 4] = lc
        # the beam: a slow sweep, wide and faint when it points at us
        ang = (t * 2 * math.pi / 12.0) % (2 * math.pi)
        facing = (1 + math.cos(ang)) / 2
        lamp = 0.35 + 0.65 * facing ** 6
        ys0, ys1 = max(0, lamp_y - 120), min(H, lamp_y + 120)
        bx0, bx1 = max(0, lx - int(W * 0.45)), min(W, lx + int(W * 0.45))
        Y = self.yy[ys0:ys1] - lamp_y
        X = self.xx[:, bx0:bx1] - lx
        d = np.sqrt(X ** 2 + Y ** 2) + 1
        halo = np.exp(-d / (6 + 14 * lamp))[..., None] * lamp
        dirx = math.sin(ang)
        cone = np.clip(1 - np.abs(Y / (np.abs(X) + 20)) * 4, 0, 1) * (X * dirx > 0) * abs(dirx) ** 0.5
        cone = cone * np.exp(-np.abs(X) / (W * 0.25)) * (0.08 + 0.25 * (1 - abs(dirx)))
        beam = np.clip(halo * 1.3 + cone[..., None] * max(0.25, dark), 0, 1.5)
        f[ys0:ys1, bx0:bx1] += beam * np.array([255, 236, 180], np.float32)
        # lamp reflection: a column of light on the water
        ry = np.arange(HZ, H)
        c0, c1 = lx - 10, lx + 11
        refl = np.exp(-((self.xx[:, c0:c1] - lx) / 3.0) ** 2) * np.exp(-(ry[:, None] - HZ) / (40 + 80 * lamp)) * lamp
        f[HZ:, c0:c1] += (refl * glint[:, c0:c1] * 1.4)[..., None] * np.array([255, 220, 150], np.float32)
        # rain in "Night Rain"
        if pal["id"] == "night":
            r = self.rain
            ry2 = ((r[:, 1] + t * 520 * r[:, 2]) % H).astype(int)
            rx = ((r[:, 0] - t * 60) % W).astype(int)
            for k in range(14):
                yy = np.clip(ry2 + k, 0, H - 1)
                xx = np.clip(rx - k // 4, 0, W - 1)
                f[yy, xx] += 14
        # film grain, faint, so the gradients never band on YouTube's encoder
        f += self.grain[int(t * FPS) % len(self.grain)]
        # caption
        rgb, alpha, sh = self.caption_layer(st.now, st.counts)
        b0 = int(H * 0.80)
        f[b0:] *= self.vign[b0:]
        for r0, r1 in self.cap_rows:
            g = f[r0:r1] * (1 - sh[r0:r1] * 0.55)
            a = alpha[r0:r1]
            f[r0:r1] = g + (rgb[r0:r1] - g) * a
        np.clip(f, 0, 255, out=f)
        return f.astype(np.uint8)


def worker(k, n_workers, t0, q):
    st = RadioState()
    st.start()
    sc = Scene()
    sc.background(t0 + TIME_SHIFT, palette_at(t0 + TIME_SHIFT))
    threading.Thread(target=sc.bg_loop, args=(lambda: time.time() + TIME_SHIFT,), daemon=True).start()
    time.sleep(1.0)
    n = k
    while True:
        t = t0 + n / FPS
        lag = t - time.time()
        if lag > 0.5:                                    # do not run far ahead of the clock
            time.sleep(lag - 0.5)
        q.put((n, sc.frame(t + TIME_SHIFT, st).tobytes()))
        n += n_workers


def main():
    import multiprocessing as mp
    nw = int(os.environ.get("TV_WORKERS", 3))
    t0 = time.time() + 3.0
    qs = [mp.Queue(maxsize=8) for _ in range(nw)]
    for k in range(nw):
        mp.Process(target=worker, args=(k, nw, t0, qs[k]), daemon=True).start()
    out = sys.stdout.buffer
    n, last = 0, None
    while True:
        target = t0 + n / FPS
        if time.time() - target > 2.0 / FPS and last is not None:
            out.write(last)                              # a worker is late: repeat, keep the frame count exact
            try:                                         # and drop its stale frame if it is waiting
                qs[n % nw].get_nowait()
            except Exception:
                pass
        else:
            m, last = qs[n % nw].get()
            while m < n:                                 # skip anything older than the slot
                m, last = qs[n % nw].get()
            wait = target - time.time()
            if wait > 0:
                time.sleep(wait)
            out.write(last)
        n += 1
        if DURATION and n >= DURATION * FPS:
            out.flush()
            # Let multiprocessing shut down daemon workers and close the pipe.
            return


if __name__ == "__main__":
    main()
