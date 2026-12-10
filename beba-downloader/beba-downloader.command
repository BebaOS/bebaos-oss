#!/bin/bash
# Bấm đúp file này trên máy Mac để mở BeBa Downloader. Nó mở trình duyệt mặc định cho anh.
cd "$(dirname "$0")" || exit 1
command -v python3 >/dev/null || { echo "Python 3 is required. Install it from https://www.python.org/downloads/ then try again."; read -r -p "Press Enter to close..." _; exit 1; }
exec python3 server.py
