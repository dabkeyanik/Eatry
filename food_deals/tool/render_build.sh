#!/usr/bin/env bash
#
# Build the Flutter web bundle on Render.
#
# Render's build image has no Flutter SDK, so we fetch one. The version is
# pinned rather than tracking `stable` so a Flutter release can't silently
# change what production builds from.
set -euo pipefail

FLUTTER_VERSION="3.41.7"
FLUTTER_DIR="${FLUTTER_DIR:-$HOME/flutter}"

if [ ! -x "$FLUTTER_DIR/bin/flutter" ]; then
  echo "==> Fetching Flutter $FLUTTER_VERSION"
  git clone --depth 1 --branch "$FLUTTER_VERSION" \
    https://github.com/flutter/flutter.git "$FLUTTER_DIR"
else
  echo "==> Reusing cached Flutter at $FLUTTER_DIR"
fi

export PATH="$FLUTTER_DIR/bin:$PATH"

# Render clones the repo without ownership matching the build user, which
# makes git refuse to run inside the Flutter checkout.
git config --global --add safe.directory "$FLUTTER_DIR" || true

flutter --version

cd "$(dirname "$0")/.."

flutter pub get

# Supabase config comes from Render's environment, not from the committed
# .env (which is gitignored). If they are unset the compiled-in defaults in
# lib/main.dart apply, so an unconfigured deploy still builds and runs.
DEFINES=()
if [ -n "${SUPABASE_URL:-}" ]; then
  DEFINES+=(--dart-define=SUPABASE_URL="$SUPABASE_URL")
fi
if [ -n "${SUPABASE_ANON_KEY:-}" ]; then
  DEFINES+=(--dart-define=SUPABASE_ANON_KEY="$SUPABASE_ANON_KEY")
fi

echo "==> Building web bundle (${#DEFINES[@]} dart-define(s) supplied)"
# --base-href=/app/: the site root now serves the marketing site
# (website/, see tool/render_build.sh at the repo root, which calls this
# script and then assembles both into one deploy) -- the app itself is
# mounted at /app.
flutter build web --release --base-href=/app/ "${DEFINES[@]}"

echo "==> Built food_deals/build/web"
