#!/bin/bash
# errata radio TV: scene2.py frames + the live radio audio -> H.264/AAC.
# Usage: stream.sh OUT   (OUT = rtmp://... URL, or a file path for a test)
# YouTube ingest wants keyframes every 2 s, CBR-ish video, AAC 44.1/48 kHz.
set -o pipefail
OUT="${1:?output url or file}"
FPS="${TV_FPS:-24}"
FMT=flv; case "$OUT" in *.mp4) FMT=mp4;; *.ts) FMT=mpegts;; esac
cd "$(dirname "$0")"
export OMP_WAIT_POLICY="${OMP_WAIT_POLICY:-passive}"   # threads sleep between loops: 20 -> 24 fps with ~25% less CPU on a busy server
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"   # on a busy server 4 threads draw as fast as 7 and leave room for others
export RADIO_URL="${RADIO_URL:-https://radio.errata.page}"
LIMIT=()
if [[ -n "${TV_SECONDS:-}" && ! "$TV_SECONDS" =~ ^0+([.]0+)?$ ]]; then
  LIMIT=(-t "$TV_SECONDS")
fi
exec python3 "${TV_SCENE:-scene2.py}" | ffmpeg -hide_banner -loglevel warning -stats_period 5 -stats \
  -f rawvideo -pix_fmt rgb24 -s "${TV_W:-1280}x${TV_H:-720}" -r "$FPS" -thread_queue_size 12 -i - \
  -user_agent errata-tv-relay -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 -thread_queue_size 1024 \
  -i "${RADIO_AUDIO_URL:-${RADIO_URL%/}}/stream.mp3" \
  -map 0:v -map 1:a \
  -c:v libx264 -threads:v 2 -filter_threads 1 -preset veryfast -tune film -pix_fmt yuv420p -g $((FPS*2)) -keyint_min $((FPS*2)) -sc_threshold 0 \
  -b:v 3000k -maxrate 3000k -bufsize 6000k -x264-params "nal-hrd=cbr" \
  -c:a aac -b:a 160k -ar 44100 -ac 2 \
  "${LIMIT[@]}" -f "$FMT" "$OUT"
