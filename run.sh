#!/bin/bash
# Starts GuitarAI. Installs project-local dependencies the first time.
#   ./run.sh            build and open the app
#   ./run.sh --dev      hot reload for frontend work
#   ./run.sh --no-open  do not open a browser window
set -euo pipefail
cd "$(dirname "$0")"

PORT=8321
DEV=0
OPEN=1
for arg in "$@"; do
  case "$arg" in
    --dev) DEV=1 ;;
    --no-open) OPEN=0 ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done

missing=()
command -v uv >/dev/null || missing+=(uv)
command -v npm >/dev/null || missing+=(node)
command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null || missing+=(ffmpeg)
if [ ${#missing[@]} -gt 0 ]; then
  echo "GuitarAI needs: ${missing[*]}. Install with:  brew install ${missing[*]}" >&2
  exit 1
fi

if curl -sf -m 2 "http://127.0.0.1:$PORT/api/health" >/dev/null; then
  echo "GuitarAI is already running at http://127.0.0.1:$PORT"
  [ $OPEN = 1 ] && open "http://127.0.0.1:$PORT"
  exit 0
fi

echo "Checking dependencies..."
uv sync --project backend --quiet
if [ ! -d frontend/node_modules ] || [ frontend/package-lock.json -nt frontend/node_modules/.package-lock.json ]; then
  npm --prefix frontend ci --no-audit --no-fund
fi

URL="http://127.0.0.1:$PORT"
if [ $DEV = 1 ]; then
  URL="http://127.0.0.1:5173"
elif [ ! -f frontend/dist/index.html ] ||
  [ -n "$(find frontend/src frontend/public frontend/index.html frontend/package.json frontend/vite.config.ts -newer frontend/dist/index.html -print -quit)" ]; then
  echo "Building the interface..."
  npm --prefix frontend run build --silent -- --logLevel warn
fi

if [ $OPEN = 1 ]; then
  (for _ in $(seq 60); do
    curl -sf -m 1 -o /dev/null "$URL" && open "$URL" && break
    sleep 0.5
  done) &
fi

echo "GuitarAI: $URL  (Ctrl+C to stop)"
if [ $DEV = 1 ]; then
  trap 'kill 0' EXIT
  npm --prefix frontend run dev &
  uv run --project backend guitar-ai --port $PORT
else
  exec uv run --project backend guitar-ai --port $PORT
fi
