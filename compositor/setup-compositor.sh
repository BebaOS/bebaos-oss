#!/usr/bin/env bash
set -euo pipefail

# Script fork & build labwc compositor trên Debian/Linux
echo "[1/3] Installing wlroots & labwc build dependencies..."
sudo apt-get update
sudo apt-get install -y \
  meson ninja-build pkg-config git gcc \
  libwlroots-dev libwayland-dev wayland-protocols \
  libinput-dev libxkbcommon-dev libpixman-1-dev \
  libcairo2-dev libpango1.0-dev libxml2-dev libglib2.0-dev

echo "[2/3] Cloning labwc upstream..."
if [ ! -d "labwc-src" ]; then
  git clone https://github.com/labwc/labwc.git labwc-src
fi

cd labwc-src
echo "[3/3] Building labwc..."
meson setup build --prefix=/usr/local
ninja -C build
echo "Build complete! Install with: sudo ninja -C build install"
