#!/usr/bin/env bash
# One-step setup for macOS and Linux:    ./setup.sh
#
# Everything is installed INSIDE this folder. Nothing else on your computer
# is changed, and deleting the folder removes it all again.
#
#   .pixi-home/   the pixi program (a single file that installs the rest) and its downloads
#   .pixi/        the workshop environment: Python, Tesseract, GDAL, PDAL, Jupyter ...

set -euo pipefail
cd "$(dirname "$0")"

PIXI_VERSION="v0.86.0"
export PIXI_HOME="$PWD/.pixi-home"
export PIXI_CACHE_DIR="$PIXI_HOME/cache"   # keep downloads in this folder too, not in your home folder
PIXI="$PIXI_HOME/bin/pixi"

echo
echo "== Mapping Middle-earth: setup =="
echo

# ---- 1. Get pixi ------------------------------------------------------------
if [ -x "$PIXI" ]; then
  echo "[1/3] pixi is already here."
else
  case "$(uname -s)" in
    Darwin) os="apple-darwin" ;;
    Linux)  os="unknown-linux-musl" ;;
    *) echo "This script is for macOS and Linux. On Windows, double-click setup.bat instead."; exit 1 ;;
  esac
  case "$(uname -m)" in
    arm64 | aarch64) arch="aarch64" ;;
    x86_64 | amd64)  arch="x86_64" ;;
    *) echo "Sorry, pixi has no download for this kind of processor ($(uname -m))."
       echo "Use GitHub Codespaces instead: see README.md."; exit 1 ;;
  esac
  if [ "$os" = "unknown-linux-musl" ] && [ "$arch" = "aarch64" ]; then
    echo "Sorry, the workshop environment is not available for ARM Linux."
    echo "Use GitHub Codespaces instead: see README.md."; exit 1
  fi
  file="pixi-${arch}-${os}.tar.gz"
  url="https://github.com/prefix-dev/pixi/releases/download/${PIXI_VERSION}/${file}"

  echo "[1/3] Downloading pixi ${PIXI_VERSION} into this folder ..."
  mkdir -p "$PIXI_HOME/bin"
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  if command -v curl >/dev/null 2>&1; then
    curl -fL --progress-bar -o "$tmp/$file" "$url"
    curl -fsL -o "$tmp/$file.sha256" "$url.sha256" || true
  elif command -v wget >/dev/null 2>&1; then
    wget -q --show-progress -O "$tmp/$file" "$url"
    wget -q -O "$tmp/$file.sha256" "$url.sha256" || true
  else
    echo "Neither curl nor wget was found. Please install one of them and run ./setup.sh again."; exit 1
  fi

  # Check the download arrived intact, when the tools to do so are available.
  if [ -s "$tmp/$file.sha256" ]; then
    expected="$(cut -d' ' -f1 < "$tmp/$file.sha256")"
    if command -v shasum >/dev/null 2>&1; then
      actual="$(shasum -a 256 "$tmp/$file" | cut -d' ' -f1)"
    elif command -v sha256sum >/dev/null 2>&1; then
      actual="$(sha256sum "$tmp/$file" | cut -d' ' -f1)"
    else
      actual="$expected"
    fi
    if [ "$expected" != "$actual" ]; then
      echo "The pixi download looks damaged (checksum mismatch). Please run ./setup.sh again."; exit 1
    fi
  fi
  tar -xzf "$tmp/$file" -C "$PIXI_HOME/bin"
  chmod +x "$PIXI"
fi

# ---- 2. Install the workshop environment --------------------------------------
echo
echo "[2/3] Installing the workshop environment."
echo "      This downloads about 500 MB the first time, so give it a few minutes."
echo "      It needs about 3 GB of free disk space."
echo
if [ -f pixi.lock ]; then
  "$PIXI" install --frozen      # exactly the versions the workshop was tested with
else
  "$PIXI" install
fi

# ---- 3. Check it ----------------------------------------------------------------
echo
echo "[3/3] Checking that everything works ..."
echo
"$PIXI" run check

echo
echo "Setup finished. To open the workshop, run:   ./start.sh"
echo
