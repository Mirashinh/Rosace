#!/bin/bash
# Starts Rosace. Installs project-local dependencies the first time.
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
  echo "Rosace needs: ${missing[*]}. Install with:  brew install ${missing[*]}" >&2
  exit 1
fi

echo "Checking dependencies..."
uv sync --project backend --quiet
if [ ! -d frontend/node_modules ] || [ frontend/package-lock.json -nt frontend/node_modules/.package-lock.json ]; then
  npm --prefix frontend ci --no-audit --no-fund
fi

LAUNCH=(--port "$PORT")
if [ $OPEN = 0 ]; then LAUNCH+=(--no-open); fi
if [ $DEV = 1 ]; then
  vite_log=$(mktemp)
  (cd frontend && NO_COLOR=1 exec node node_modules/vite/bin/vite.js) >"$vite_log" 2>&1 &
  vite_pid=$!
  trap 'kill "$vite_pid" 2>/dev/null || true; rm -f "$vite_log"' EXIT
  for _ in $(seq 60); do
    if grep -q 'Local:.*http://127\.0\.0\.1:5173/' "$vite_log" || ! kill -0 "$vite_pid" 2>/dev/null; then
      break
    fi
    sleep 0.5
  done
  cat "$vite_log"
  if ! grep -q 'Local:.*http://127\.0\.0\.1:5173/' "$vite_log"; then
    exit 1
  fi
  uv run --project backend rosace "${LAUNCH[@]}" --dev-port 5173
else
  if [ ! -f frontend/dist/index.html ] ||
    [ -n "$(find frontend/src frontend/public frontend/index.html frontend/package.json frontend/vite.config.ts -newer frontend/dist/index.html -print -quit)" ]; then
    echo "Building the interface..."
    npm --prefix frontend run build --silent -- --logLevel warn
  fi
  exec uv run --project backend rosace "${LAUNCH[@]}"
fi
