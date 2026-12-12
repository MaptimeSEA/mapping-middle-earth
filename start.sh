#!/usr/bin/env bash
# Open the workshop notebook in your browser (macOS and Linux):    ./start.sh

set -euo pipefail
cd "$(dirname "$0")"

export PIXI_HOME="$PWD/.pixi-home"
export PIXI_CACHE_DIR="$PIXI_HOME/cache"
PIXI="$PIXI_HOME/bin/pixi"

if [ ! -x "$PIXI" ]; then
  echo "The workshop is not set up yet. Run ./setup.sh first."
  exit 1
fi

echo "Opening the workshop in your browser. Leave this window open; press Ctrl+C here when you are done."
exec "$PIXI" run lab "$@"
