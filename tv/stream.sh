#!/bin/bash
# errata radio TV: scene.py frames + the live radio audio -> H.264/AAC.
# Usage: stream.sh OUT   (OUT = rtmp://... URL, or a file path for a test)
# YouTube ingest wants keyframes every 2 s, CBR-ish video, AAC 44.1/48 kHz.
set -o pipefail
OUT="${1:?output url or file}"
FPS="${TV_FPS:-24}"
FMT=flv; case "$OUT" in *.mp4) FMT=mp4;; *.ts) FMT=mpegts;; esac
cd "$(dirname "$0")"
exec python3 scene.py | ffmpeg -hide_banner -loglevel warning -stats_period 5 -stats \
  -analyzeduration 100000 -probesize 8192 -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 -thread_queue_size 1024 \
  -i "${RADIO_URL:-http://127.0.0.1:8795}/stream.mp3" \
  -f rawvideo -pix_fmt rgb24 -s "${TV_W:-1280}x${TV_H:-720}" -r "$FPS" -thread_queue_size 64 -i - \
  -map 1:v -map 0:a \
  -c:v libx264 -threads 2 -preset veryfast -tune film -pix_fmt yuv420p -g $((FPS*2)) -keyint_min $((FPS*2)) -sc_threshold 0 \
  -b:v 3000k -maxrate 3000k -bufsize 6000k -x264-params "nal-hrd=cbr" \
  -c:a aac -b:a 160k -ar 44100 -ac 2 \
  ${TV_SECONDS:+-t $TV_SECONDS} -f "$FMT" "$OUT"
