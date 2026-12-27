#!/bin/bash
# Makes build/Rosace.zip, to give to somebody else. It holds the app, and nothing of yours:
# no songs, no models, no accounts.
set -euo pipefail
cd "$(dirname "$0")/.."
npm --prefix frontend run build --silent -- --logLevel warn
rm -rf build/Rosace build/Rosace.zip
mkdir -p build/Rosace/app/frontend
git archive HEAD backend | tar x -C build/Rosace/app
rm -rf build/Rosace/app/backend/tests
cp -R frontend/dist build/Rosace/app/frontend/dist
cp LICENSE THIRD_PARTY_NOTICES.md PRIVACY.md SECURITY.md build/Rosace/app/
cp scripts/Rosace.command scripts/START-HERE.txt build/Rosace/
(cd build && zip -qry Rosace.zip Rosace)
rm -rf build/Rosace
echo "build/Rosace.zip, $(du -h build/Rosace.zip | cut -f1)"
