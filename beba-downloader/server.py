#!/usr/bin/env python3
"""BeBa Downloader - a tiny local web app that downloads big files fast.

It uses aria2 (many parallel connections) when available, falling back to curl, and serves a small
web UI from 127.0.0.1 so it works in any browser (Chrome, Firefox, Safari). Nothing leaves your machine.

Run:  python3 server.py   (opens your browser automatically)
Stop: close the terminal / press Ctrl-C.
Self-test (no network): python3 server.py --self-test
"""
import http.server
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOKEN = secrets.token_urlsafe(12)
DEFAULT_DIR = Path(os.environ.get("BEBA_DL_DIR", str(Path.home() / "Downloads")))
JOBS: dict[str, dict] = {}
LOCK = threading.Lock()


def fmt_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return (f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}")
        n /= 1024
    return f"{n:.1f} TB"


def fmt_eta(done: int, total: int, speed: float) -> str:
    if not total or speed <= 0 or done >= total:
        return ""
    s = int((total - done) / speed)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return (f"{h}h{m:02d}m" if h else f"{m}m{s:02d}s" if m else f"{s}s")


def safe_name(url: str) -> str:
    from urllib.parse import urlparse
    base = os.path.basename(urlparse(url).path.rstrip("/")) or "download.bin"
    return re.sub(r"[^A-Za-z0-9._-]", "_", base)


def head_total(url: str) -> int:
    """Total size in bytes from a HEAD/GET Content-Length (0 if unknown). Follows redirects."""
    try:
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=20) as r:
            return int(r.headers.get("Content-Length") or 0)
    except Exception:
        return 0


def downloader_cmd(url: str, out_dir: Path, name: str) -> list[str]:
    if shutil.which("aria2c"):
        return ["aria2c", "-c", "-x16", "-s16", "-k1M", "--file-allocation=none",
                "--summary-interval=0", "--console-log-level=error", "--dir", str(out_dir), "-o", name, url]
    # curl có sẵn trên macOS; tải tiếp nếu dở, 1 luồng (chậm hơn)
    return ["curl", "-L", "-C", "-", "--retry", "5", "--retry-delay", "2", "-o", str(out_dir / name), url]


def run_job(job_id: str):
    job = JOBS[job_id]
    out_dir = Path(job["dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    name = job["name"]
    target = out_dir / name
    job["total"] = head_total(job["url"])
    job["tool"] = "aria2" if shutil.which("aria2c") else "curl"
    cmd = downloader_cmd(job["url"], out_dir, name)
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except OSError as e:
        job.update(status="error", error=f"cannot start downloader: {e}")
        return
    last_done, last_t = 0, time.time()
    while proc.poll() is None:
        time.sleep(1)
        done = target.stat().st_size if target.exists() else 0
        now = time.time()
        dt = now - last_t
        if dt > 0:
            job["speed"] = max(0.0, (done - last_done) / dt)
            last_done, last_t = done, now
        job["done"] = done
    err = (proc.stderr.read().decode("utf-8", "replace").strip() if proc.stderr else "")
    if proc.returncode != 0:
        job.update(status="error", error=err[-300:] or f"downloader exited {proc.returncode}")
        return
    job["done"] = target.stat().st_size if target.exists() else job.get("done", 0)
    # tự giải nén artifact .zip của GitHub để ra file ISO
    if name.lower().endswith(".zip") and zipfile.is_zipfile(target):
        try:
            with zipfile.ZipFile(target) as z:
                z.extractall(out_dir)
                job["extracted"] = [n for n in z.namelist() if not n.endswith("/")]
            target.unlink(missing_ok=True)
        except Exception as e:
            job["extract_error"] = str(e)
    job.update(status="done", speed=0.0, finished_at=time.time())


def reveal(path: Path):
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", "-R", str(path)] if path.exists() else ["open", str(path.parent)], timeout=5)
        elif sys.platform.startswith("win"):
            subprocess.run(["explorer", "/select,", str(path)], timeout=5)
        else:
            subprocess.run(["xdg-open", str(path.parent)], timeout=5)
    except Exception:
        pass


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _auth(self) -> bool:
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(self.path).query)
        return (q.get("t", [""])[0] == TOKEN) or (self.headers.get("X-Token") == TOKEN)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            html = (HERE / "index.html").read_text(encoding="utf-8").replace("__TOKEN__", TOKEN)
            html = html.replace("__DEFAULT_DIR__", str(DEFAULT_DIR))
            body = html.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/status":
            if not self._auth():
                return self._json(403, {"error": "forbidden"})
            with LOCK:
                return self._json(200, {"jobs": list(JOBS.values()), "default_dir": str(DEFAULT_DIR)})
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._auth():
            return self._json(403, {"error": "forbidden"})
        length = min(int(self.headers.get("Content-Length", 0)), 8192)
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self._json(400, {"error": "bad json"})
        path = self.path.split("?", 1)[0]
        if path == "/api/download":
            url = str(data.get("url", "")).strip()
            if not re.match(r"^https?://", url):
                return self._json(400, {"error": "Enter a http(s) link"})
            out = Path(str(data.get("dir") or DEFAULT_DIR)).expanduser()
            name = safe_name(str(data.get("name") or "") or url)
            job_id = secrets.token_hex(6)
            job = {"id": job_id, "url": url, "name": name, "dir": str(out),
                   "status": "running", "done": 0, "total": 0, "speed": 0.0}
            with LOCK:
                JOBS[job_id] = job
            threading.Thread(target=run_job, args=(job_id,), daemon=True).start()
            return self._json(200, {"id": job_id})
        if path == "/api/reveal":
            job = JOBS.get(str(data.get("id")))
            if job:
                reveal(Path(job["dir"]) / job["name"])
            return self._json(200, {"ok": True})
        self._json(404, {"error": "not found"})


def self_test():
    assert fmt_size(0) == "0 B"
    assert fmt_size(1536) == "1.5 KB"
    assert fmt_size(2 * 1024**3) == "2.0 GB"
    assert fmt_eta(0, 0, 0) == ""
    assert fmt_eta(50, 100, 50) == "1s"
    assert fmt_eta(0, 100 * 1024**2, 1024**2) == "1m40s"
    assert safe_name("https://x.io/a/b/bebaos-desktop-1.0.2-amd64.iso?token=1") == "bebaos-desktop-1.0.2-amd64.iso"
    assert safe_name("https://x.io/") == "download.bin"
    print("self-test OK")


def free_port(start: int = 8766) -> int:
    for p in range(start, start + 20):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    return start


def main():
    if "--self-test" in sys.argv:
        return self_test()
    port = free_port()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/?t={TOKEN}"
    print(f"BeBa Downloader running at {url}", flush=True)
    print("Keep this window open while downloading. Press Ctrl-C to stop.", flush=True)
    if "--no-open" not in sys.argv:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
