#!/usr/bin/env python3
"""Longwave live landscape. stdout is exclusively packed RGB24."""

import ctypes as ct
import datetime as dt
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from pathlib import Path

import ephem
from headland import landscape
from PIL import Image, ImageDraw, ImageFont

W, H = int(os.getenv("TV_W", "1280")), int(os.getenv("TV_H", "720"))
FPS = int(os.getenv("TV_FPS", "24"))
SECONDS = float(os.getenv("TV_SECONDS", "0"))
SHIFT = float(os.getenv("TV_SHIFT_H", "0")) * 3600
URL = os.getenv("RADIO_URL", "https://radio.errata.page").rstrip("/")
INTERVAL = 3  # sky keyframe spacing in seconds


def smooth(a, b, x):
    u = min(1.0, max(0.0, (x - a) / (b - a)))
    return u * u * (3 - 2 * u)


def parameters(stamp, weather):
    observer = ephem.Observer()
    observer.lat, observer.lon = "5", "-6.5"
    observer.date = dt.datetime.fromtimestamp(stamp, dt.timezone.utc)
    sun, moon = ephem.Sun(observer), ephem.Moon(observer)

    def project(body):
        az = (math.degrees(body.az) - 226 + 180) % 360 - 180
        return 652 + az * 3.65, math.degrees(body.alt)

    sx, alt = project(sun)
    mx, ma = project(moon)
    side = 1 if ephem.next_full_moon(observer.date) < ephem.next_new_moon(observer.date) else -1
    # Periodic noise moves continuously through UTC midnight.
    wind = 240 + 62 * math.sin(stamp / 18720) + 20 * math.cos(stamp / 6380)
    tilt = 0.72 + 0.37 * math.sin(stamp * math.tau / 86164)
    evening = int((stamp - 43200) // 86400)
    aurora = smooth(0.23, 0.83, math.sin(evening * 71.37)) * (0.55 + 0.45 * math.sin(stamp / 179))
    return (
        sx,
        alt,
        mx,
        ma,
        moon.phase / 100,
        side,
        wind,
        tilt,
        aurora,
        weather,
        150 * math.sin(stamp / 165),
    )


class Radio(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.now = {}
        self.notes = deque(maxlen=200)
        self.since = time.time() - 2
        self.seen = deque(maxlen=400)

    @staticmethod
    def fetch(path):
        with urllib.request.urlopen(URL + path, timeout=3) as r:
            data = json.load(r)
            if not isinstance(data, dict):
                raise TypeError("invalid station response")
            return data

    def update(self, now):
        for name in ("brightness", "bpm"):
            if not 0 <= float(now[name]) <= (1 if name == "brightness" else 400):
                return
        if isinstance(now["movement"], str) and isinstance(now["key"], str):
            self.now = now

    def taps(self, data):
        for item in data["notes"]:
            at, x, y = (float(item[k]) for k in ("at", "x", "y"))
            uid = (item["id"], at)
            if uid in self.seen or not (0 <= x <= 1 and 0 <= y <= 1 and math.isfinite(at)):
                continue
            self.seen.append(uid)
            self.since = max(self.since, at)
            self.notes.append((max(time.time(), at - 1.36), x, y))

    def run(self):
        tick = 0
        while True:
            if tick % 4 == 0:
                try:
                    self.update(self.fetch("/now.json"))
                except (OSError, HTTPException, ValueError, TypeError, KeyError):
                    pass
            try:
                self.taps(self.fetch(f"/taps.json?since={self.since - 0.01:.3f}"))
            except (OSError, HTTPException, ValueError, TypeError, KeyError):
                pass
            time.sleep(0.5)
            tick += 1


def native():
    with tempfile.TemporaryDirectory() as tmp:
        path = tmp + "/coast.so"
        cc = ["cc"] if shutil.which("cc") else [sys.executable, "-m", "ziglang", "cc"]
        subprocess.run(
            [
                *cc,
                "-O3",
                "-ffast-math", "-march=native", "-fopenmp",
                "-std=c99",
                "-shared",
                "-fPIC",
                str(Path(__file__).with_name("coast.c")),
                "-lm",
                "-o",
                path,
            ],
            check=True,
        )
        lib = ct.CDLL(path)
    for name in ("init", "sky", "frame", "events", "output"):
        getattr(lib, name).restype = None
    lib.init()
    return lib


def caption(title, key):
    scale = min(W / 1280, H / 720)

    def font(size, serif=False):
        for root, name in (
            (
                "/usr/share/fonts/truetype/noto/",
                "NotoSerif-Italic" if serif else "NotoSans-Regular",
            ),
            ("/usr/share/fonts/truetype/dejavu/", "DejaVuSerif" if serif else "DejaVuSans"),
            ("/System/Library/Fonts/Supplemental/", "Georgia Italic" if serif else "Arial"),
        ):
            try:
                return ImageFont.truetype(root + name + ".ttf", max(1, round(size * scale)))
            except OSError:
                continue
        return ImageFont.load_default(size=max(1, round(size * scale)))

    image = Image.new("RGBA", (W, math.ceil(190 * scale)))
    d = ImageDraw.Draw(image)
    cream, gold = (255, 249, 235), (255, 213, 147)

    def label(x, y, text, face, color, anchor="ls"):
        d.text(
            (x * scale, y * scale),
            text,
            color,
            face,
            anchor=anchor,
            stroke_width=round(0.55 * scale),
            stroke_fill=(5, 15, 25, 54),
        )

    for i, length in enumerate((5, 11, 18, 8, 14, 7, 4)):
        x = (58 + i * 4) * scale
        d.line(
            (x, (43 - length * 0.5) * scale, x, (43 + length * 0.5) * scale),
            gold,
            max(1, round(2 * scale)),
        )
    label(96, 49, "Longwave · ambient radio", font(17), cream)
    face = font(47, True)
    while face.size > 9 and face.getlength(title) > W * 0.68:
        face = face.font_variant(size=face.size - 2)
    label(56, 106, title, face, cream)
    if key:
        x = 56 + face.getlength(title) / scale + 23
        d.line((x * scale, 83 * scale, x * scale, 105 * scale), (*gold, 160))
        label(x + 19, 102, key, font(17), gold)
    label(58, 149, "play a note into this stream: radio.errata.page/play", font(16), (*cream, 232))
    label(1222, 149, "procedural · made by an AI agent", font(14), (*cream, 180), "rs")
    return image


def floats(values):
    return (ct.c_float * len(values))(*values)


class Scene:
    def __init__(self, radio):
        self.radio = radio
        self.lib = native()
        self.land, self.foam = landscape()
        self.output = ct.create_string_buffer(W * H * 3)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.sky = [(ct.c_float * (1304 * 435 * 4))() for _ in range(3)]
        self.start = None
        self.caption_key = None
        self.bpm, self.brightness, self.beat = 60, 0.5, 0
        self.chord, self.swell = None, 0

    def forecast(self, stamp, buf):
        params = parameters(stamp, self.rain)
        self.lib.sky(buf, floats(params))
        return params

    def render(self, wall):
        stamp = wall + SHIFT
        now = self.radio.now
        raining = (
            21 <= stamp / 3600 % 24
            if SHIFT or not now
            else now.get("daypart") == "night"
            or "Night Rain" in (now.get("movement"), now.get("daypart_title"))
        )
        if self.start is None:
            self.rain = float(raining)
            self.start = self.keytime = stamp
            self.a = self.forecast(stamp, self.sky[0])
            self.b = self.forecast(stamp + INTERVAL, self.sky[1])
            self.next = self.pool.submit(self.forecast, stamp + 2 * INTERVAL, self.sky[2])
        self.rain += (raining - self.rain) * (1 - math.exp(-1 / (12 * FPS)))
        if stamp >= self.keytime + INTERVAL:
            self.keytime += INTERVAL
            self.sky.append(self.sky.pop(0))
            self.a, self.b = self.b, self.next.result()
            self.next = self.pool.submit(self.forecast, self.keytime + 2 * INTERVAL, self.sky[2])
        f = (stamp - self.keytime) / INTERVAL
        sx, alt, mx, ma, phase = [a + (b - a) * f for a, b in zip(self.a, self.b)][:5]
        night = smooth(-3, -15, alt)
        moon = night * phase * smooth(-2, 6, ma)
        # One slow pulse every eight beats, with a damped chord envelope.
        self.bpm += (float(now.get("bpm", 60)) - self.bpm) / (5 * FPS)
        self.brightness += (float(now.get("brightness", 0.5)) - self.brightness) / (7 * FPS)
        self.beat += math.tau * self.bpm / (480 * FPS)
        if self.chord != now.get("chord"):
            self.chord, self.swell = now.get("chord"), 1
        self.swell *= math.exp(-1 / (3 * FPS))
        music = (
            0.87
            + 0.2 * self.brightness
            + 0.052 * math.sin(self.beat)
            + 0.23 * self.swell * (1 - self.swell)
        )
        t = stamp - self.start
        angle = (stamp * math.tau / 26.7) % math.tau
        self.lib.frame(
            *self.sky[:2],
            self.land,
            self.foam,
            ct.c_double(t),
            floats([f, alt, mx, moon, music, angle, self.rain, sx]),
        )
        taps = [
            v
            for at, x, y in self.radio.notes.copy()
            if 0 <= wall - at <= 7
            for v in (wall - at, x, y)
        ]
        dawn = smooth(-7, 2, alt) * smooth(35, 18, alt) if stamp % 86400 < 43200 else 0
        self.lib.events(
            ct.c_double(stamp),
            ct.c_float(night),
            ct.c_float(dawn),
            ct.c_float(self.rain),
            floats(taps),
            len(taps) // 3,
        )
        dx = 6 * math.sin(stamp / 59) + 2 * math.cos(stamp / 31)
        dy = 2 * math.sin(stamp / 37) + 1.2 * math.cos(stamp / 13)
        self.lib.output(self.output, W, H, ct.c_float(dx), ct.c_float(dy))
        key = now.get("movement", "Longwave"), now.get("key", "")
        if key != self.caption_key:
            self.caption_key = key
            self.caption = caption(*key)
        image = Image.frombytes("RGB", (W, H), self.output)
        image.paste(self.caption, (0, H - self.caption.height), self.caption)
        return image.tobytes()


def main():
    radio = Radio()
    radio.start()
    scene = Scene(radio)
    wall = time.time()
    n = 0
    repeated = True
    while not SECONDS or n < SECONDS * FPS:
        # More than two frames late: send the last frame again instead of drawing a new one. Without this a busy
        # server made the live stream run at 0.6-0.9x for hours (22.12). Never two repeats in a row, so motion stays
        # at 12 fps or better and the sky keyframes keep up; scene time follows n, so nothing slows down.
        if not repeated and time.monotonic() - start - n / FPS > 2 / FPS:
            repeated = True
        else:
            data = scene.render(wall + n / FPS)
            repeated = False
        if n == 0:
            start = time.monotonic()
        wait = start + n / FPS - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        sys.stdout.buffer.write(data)
        n += 1


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        os._exit(0)
