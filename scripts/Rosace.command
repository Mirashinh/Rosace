#!/bin/bash
# Double-click to start Rosace. The first time it installs what it needs, which takes a few minutes.
cd "$(dirname "$0")/app" || exit 1
export PATH="/opt/homebrew/bin:$PATH"
export ROSACE_DATA="$HOME/Library/Application Support/Rosace/data"
export ROSACE_WEIGHTS="$HOME/Library/Application Support/Rosace/models"
PORT=8321
URL="http://127.0.0.1:$PORT"

stop() {
  printf '\n%s\n\n' "$1"
  read -r -p "Press Enter to close this window."
  exit 1
}

clear
printf 'Rosace\n\n'
[ "$(uname -m)" = arm64 ] || stop "Rosace needs a Mac with an Apple chip (M1 or newer)."
if curl -sf -m 2 "$URL/api/health" >/dev/null; then
  open "$URL"
  exit 0
fi
missing=()
command -v uv >/dev/null || missing+=(uv)
command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null || missing+=(ffmpeg)
if [ ${#missing[@]} -gt 0 ]; then
  command -v brew >/dev/null || stop "Rosace needs Homebrew. Install it from https://brew.sh and start Rosace again."
  read -r -p "Rosace needs ${missing[*]}. Install with Homebrew now? [y/n] " answer
  [ "$answer" = y ] || stop "Nothing was installed."
  brew install "${missing[@]}" || stop "Homebrew could not install ${missing[*]}."
fi
[ -d backend/.venv ] || echo "First start: downloading about 1 GB. This takes a few minutes, only once."
uv sync --project backend --no-dev --quiet || stop "The installation did not finish. Check your connection and start Rosace again."

(for _ in $(seq 120); do
  curl -sf -m 1 -o /dev/null "$URL" && open "$URL" && break
  sleep 0.5
done) &
echo "Rosace runs at $URL"
echo "Keep this window open while you play. Close it to quit."
exec uv run --project backend --no-dev rosace --port $PORT
