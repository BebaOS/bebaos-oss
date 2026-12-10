#!/usr/bin/env bash
set -euo pipefail

# BebaOS Scheduled System Cache Optimizer & Cleaner
echo "[BebaOS Maintenance] Cleaning apt cache, old logs, and stale temp files..."

if command -v apt-get >/dev/null 2>&1; then
    apt-get clean -y || true
    apt-get autoremove -y || true
fi

if command -v journalctl >/dev/null 2>&1; then
    journalctl --vacuum-time=7d || true
fi

find /var/tmp -type f -atime +7 -delete 2>/dev/null || true
find /home/*/.cache/thumbnails -type f -atime +14 -delete 2>/dev/null || true

sync
echo "[BebaOS Maintenance] Cache cleanup complete."
