#!/bin/bash
# Lets the iPhone code talk to a real Rosace on this Mac, over the network address.
#   ios/end-to-end.sh 8471      where a Rosace with songs already runs; never your own library
# At least one song needs chords and separated instruments, and one must have no chords yet.
set -euo pipefail
cd "$(dirname "$0")/RosaceKit"
MAC="http://127.0.0.1:${1:?Say on which port the test Rosace runs}/api/phone"
export DEVELOPER_DIR="${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}"

was_on=$(curl -sf "$MAC" | python3 -c 'import json, sys; print(json.load(sys.stdin)["on"])')
curl -sf -X PUT -H 'Content-Type: application/json' -d '{"on": true}' "$MAC" >/dev/null
[ "$was_on" = True ] || trap 'curl -sf -X PUT -H "Content-Type: application/json" -d "{\"on\": false}" "$MAC" >/dev/null' EXIT
ROSACE_LINK=$(curl -sf -X POST "$MAC/code" | python3 -c 'import json, sys; print(json.load(sys.stdin)["link"])')
export ROSACE_LINK
swift test --filter EndToEndTests
