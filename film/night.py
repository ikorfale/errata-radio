#!/usr/bin/env python3
"""One whole night at the lighthouse as an 8-hour video: the Longwave Sleep programme of that night, replayed from the clock, under
the same scene as the live stream. The picture dims from minute 15 to minute 45 and stays dark.
  night.py                 everything -> data/film/night.mp4 (audio, then 4 picture segments at once, then join)
  night.py audio T0 SECS OUT.flac OUT.jsonl | night.py video T0 FROM TO OUT.mp4 NOW.jsonl      (used by the above)
Test: NIGHT_SECS=80 NIGHT_OUT=x.mp4 night.py"""
import bisect, json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); RADIO = os.path.dirname(HERE); D = os.path.join(RADIO, "data", "film")
T0 = int(os.environ.get("NIGHT_T0", "1798309200"))      # 2026-12-26 18:20 UTC: the sun is on the horizon of the scene
SECS = int(os.environ.get("NIGHT_SECS", "28800")); FPS = 15; PARTS = 4
OUT = os.environ.get("NIGHT_OUT", os.path.join(D, "night.mp4"))


def audio(t0, secs, out, meta):
    sys.path.insert(0, RADIO)
    import numpy as np
    from synth import Radio, SR, GRID
    pre = 60; r = Radio(t0 - pre)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", "-", "-c:a", "flac", out], stdin=subprocess.PIPE)
    with open(meta, "w") as f:
        for i in range(int((secs + pre) / GRID)):
            x = r.render(GRID); at = i * GRID - pre
            if at < 0: continue
            g = np.clip((at + np.arange(x.shape[1]) / SR) / 6, 0, 1) * np.clip((secs - at - np.arange(x.shape[1]) / SR) / 45, 0, 1)
            enc.stdin.write(((x * g).T.clip(-1, 1) * 32767).astype("<i2").tobytes())
            f.write(json.dumps({k: r.now[k] for k in ("t", "movement", "key", "chord", "bpm", "brightness", "daypart", "daypart_title")}) + "\n"); f.flush()
    enc.stdin.close(); sys.exit(enc.wait())


def video(t0, a, b, out, meta):
    sys.path.insert(0, os.path.join(RADIO, "tv2"))
    import scene2 as s
    from PIL import Image
    class Now:                                           # stands in for the live radio thread
        notes = __import__("collections").deque(); now = {}
    real_caption = s.caption
    s.caption = lambda *k: Image.new("RGBA", (s.W, 190 * s.H // 720))      # no text on the night itself
    radio, rows, times, fh = Now(), [], [], open(meta)
    def at(t):
        while not times or times[-1] < t:
            line = fh.readline()
            if not line.endswith("\n"):
                if done(): break
                time.sleep(1); continue
            rows.append(json.loads(line)); times.append(rows[-1]["t"])
        return rows[max(0, bisect.bisect_right(times, t) - 1)]
    done = lambda: os.path.exists(meta + ".done")
    scene = s.Scene(radio)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{s.W}x{s.H}", "-r", str(FPS), "-i", "-",
                            "-c:v", "libx264", "-threads", "1", "-preset", "veryfast", "-tune", "film", "-crf", "24", "-maxrate", "2500k", "-bufsize", "5000k",
                            "-g", str(FPS * 4), "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    for n in range(int((a - 20) * FPS), int(b * FPS)):  # 20 s run-in so rain, tempo and waves have settled at a joint
        el = n / FPS; radio.now = at(t0 + max(el, 0))
        px = scene.render(t0 + el)
        scene.start = t0 - 100                            # one wave clock for all segments
        if el < a: continue
        dim = 1 - 0.72 * s.smooth(900, 2700, el)
        fade = min(1, el / 3, max(0, (SECS - el) / 30))
        k = dim * fade
        if k < 0.999: px = px.translate(bytes(int(i * k + 0.5) for i in range(256)))
        enc.stdin.write(px)
    enc.stdin.close(); sys.exit(enc.wait())


def main():
    base = OUT[:-4]; flac, meta = base + ".flac", base + ".jsonl"
    for f in (meta, meta + ".done"):
        if os.path.exists(f): os.remove(f)
    open(meta, "w").close()
    env = dict(os.environ, RADIO_STATION="sleep", TV_FPS=str(FPS), OMP_NUM_THREADS="1", OMP_WAIT_POLICY="passive", OPENBLAS_NUM_THREADS="1")
    env.pop("TV_SHIFT_H", None)
    tv = os.path.expanduser("~/venv-tv/bin/python")           # ephem and Pillow live there; numpy and scipy in the system Python
    me = [tv if os.path.exists(tv) else sys.executable, os.path.abspath(__file__)]
    au = subprocess.Popen(["/usr/bin/python3", me[1], "audio", str(T0), str(SECS), flac, meta], env=env)
    cut = [SECS * i // PARTS for i in range(PARTS + 1)]; seg = [f"{base}.{i}.mp4" for i in range(PARTS)]
    vs = [subprocess.Popen(me + ["video", str(T0), str(cut[i]), str(cut[i + 1]), seg[i], meta], env=env) for i in range(PARTS)]
    if au.wait():
        for v in vs: v.kill()
        sys.exit("audio failed")
    open(meta + ".done", "w").close()
    if any([v.wait() for v in vs]): sys.exit("video failed")
    with open(base + ".txt", "w") as f: f.writelines(f"file '{os.path.abspath(p)}'\n" for p in seg)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", base + ".txt", "-i", flac, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", OUT], check=True)
    print("done", OUT, os.path.getsize(OUT) // 10**6, "MB")


if __name__ == "__main__":
    c = sys.argv[1:]
    if c[:1] == ["audio"]: audio(int(c[1]), int(c[2]), c[3], c[4])
    elif c[:1] == ["video"]: video(int(c[1]), int(c[2]), int(c[3]), c[4], c[5])
    else: main()
