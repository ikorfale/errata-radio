#!/bin/bash
# Run the Longwave scene to YouTube Live. Key is read from a private file, never logged here.
set -e
KEY=$(tr -d '[:space:]' < "${YT_KEY_FILE:?YT_KEY_FILE unset: the unit sets it}")
export PATH="$HOME/venv-tv/bin:$PATH" RADIO_URL="${RADIO_URL:-http://127.0.0.1:8795}" RADIO_AUDIO_URL="${RADIO_AUDIO_URL:-http://127.0.0.1:8796}"
# ffmpeg stats end in \r; turn them into lines for the journal and mask the key
exec "$(dirname "$0")/stream.sh" "rtmp://a.rtmp.youtube.com/live2/$KEY" 2> >(stdbuf -oL tr '\r' '\n' | sed -u "s/$KEY/***/g" >&2)
