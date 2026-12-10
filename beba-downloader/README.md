# BeBa Downloader

A tiny, fast download helper. It grabs big files (like BebaOS ISOs) using **many parallel connections**, so it is much faster than a normal single-stream browser download, and it can **resume** if the connection drops.

The interface is a small web page served from your own computer (`127.0.0.1`), so it works in **any browser - Chrome, Firefox, or Safari** - and nothing ever leaves your machine.

> Standalone tool, shipped separately. It will be bundled into BebaOS in a later update.

## Why it is fast

| | Normal browser | BeBa Downloader |
|---|---|---|
| Connections | 1 | up to 16 (with aria2) |
| Resume after a drop | often restarts | yes |
| 2.4 GB ISO on a 50 Mbit line | ~7 min, 1 stream | a few minutes, 16 streams |

It uses [`aria2`](https://aria2.github.io/) when available (16 connections). If `aria2` is not installed it falls back to `curl` (1 connection, still resumes) so it always works.

## Install and run

1. Download this `beba-downloader` folder (or its zip) from GitHub and unzip it.
2. Start it:
   - **macOS:** double-click `beba-downloader.command`.
   - **Windows:** double-click `beba-downloader.bat`.
   - **Linux / any OS:** run `python3 server.py` in the folder.
3. Your default browser opens automatically. Keep the small terminal window open while downloading; close it to quit.

Requires **Python 3** (built in on macOS and most Linux; on Windows install it from python.org).

**For full speed, install aria2** (optional - without it the tool still works via curl):

```bash
# macOS
brew install aria2
# Debian / Ubuntu / BebaOS
sudo apt install aria2
```

## How to use

1. Paste a **direct download link** into the box. You can copy a link from any browser (right-click a download, "Copy Link").
2. Optionally set a different file name or save folder (default: your Downloads folder).
3. Click **Download fast**. You will see a live progress bar, speed, and time left.
4. When it finishes you get a **notification** and a toast message. Click **Open folder** to reveal the file.

`.zip` artifacts from GitHub Actions are unzipped automatically.

## Privacy and safety

- The web UI is served only on `127.0.0.1` (your machine). It is not reachable from the network.
- Every action is protected by a random token generated at each start, so other local web pages cannot drive it.
- The tool only downloads the link you paste. It does not send your data anywhere.

## Options (environment variables)

- `BEBA_DL_DIR` - default save folder (default: `~/Downloads`).
- `BEBA_DL_PORT` - starting port to try (default: `8766`).
- `python3 server.py --no-open` - do not open the browser automatically.
- `python3 server.py --self-test` - run the built-in checks (no network).

## Download BebaOS with it

Once a BebaOS release is published, copy the ISO link from <https://bebaos.io.vn> and paste it in. Done.
