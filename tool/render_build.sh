#!/usr/bin/env bash
#
# Combined build for the eatry-web Render service: the marketing site
# (website/) at the root, the Flutter app (food_deals/) at /app.
#
# food_deals/tool/render_build.sh is still "how to build the Flutter piece"
# (unchanged responsibility, just now building with --base-href=/app/) --
# this script is "how to assemble the whole site" from repo root, which is
# where Render's build actually runs.
set -euo pipefail

bash food_deals/tool/render_build.sh

echo "==> Assembling dist/ (website/ at root, food_deals build at /app)"
rm -rf dist
mkdir -p dist/app
cp -r website/. dist/
# Dev-only files, not site content -- website/ isn't split into a separate
# "servable" subdirectory, so exclude by name instead of by copying only a
# known-good list (keeps this working automatically as generate.py adds
# pages, rather than needing an update here every time it does).
rm -f dist/generate.py dist/README.md dist/*.py
rm -rf dist/__pycache__
cp -r food_deals/build/web/. dist/app/

echo "==> Built dist/"
