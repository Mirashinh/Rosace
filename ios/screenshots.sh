#!/bin/bash
# Draws the screens of the iPhone app to ios/screenshots, on a Mac and without a simulator.
#   ios/screenshots.sh 8471     where a test Rosace with invented songs runs; never your own library
# The songs it shows are named in Rosace/Screenshots.swift.
set -euo pipefail
cd "$(dirname "$0")"
MAC="http://127.0.0.1:${1:?Say on which port the test Rosace runs}/api/phone"
BUILD="${2:-build}"
export DEVELOPER_DIR="${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}"
mkdir -p screenshots
xcodebuild -project Rosace.xcodeproj -scheme Rosace -derivedDataPath "$BUILD" -quiet \
  -destination 'platform=macOS,variant=Mac Catalyst,arch=arm64' CODE_SIGNING_ALLOWED=NO build
curl -sf -X PUT -H 'Content-Type: application/json' -d '{"on": true}' "$MAC" >/dev/null
ROSACE_LINK=$(curl -sf -X POST "$MAC/code" | python3 -c 'import json, sys; print(json.load(sys.stdin)["link"])')
export ROSACE_LINK ROSACE_PICTURES="$PWD/screenshots"
"$BUILD/Build/Products/Debug-maccatalyst/Rosace.app/Contents/MacOS/Rosace"
# 256 colours are enough for these, and take a fraction of the space in Git.
for picture in screenshots/*.png; do
  ffmpeg -v error -y -i "$picture" -vf "split[a][b];[a]palettegen=stats_mode=single[p];[b][p]paletteuse=dither=none" \
    "$picture.small.png" && mv "$picture.small.png" "$picture"
done
