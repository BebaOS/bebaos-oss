#!/usr/bin/env python3
"""Tai nhanh file lon (ISO BebaOS) bang cach chia thanh nhieu manh tai song song.

Diem chinh cho artifact GitHub: link tai la link tam het han ~1 phut. Tool lay link moi dinh ky va
truoc moi manh, nen link luon con hieu luc trong suot qua trinh. Moi manh nho (mac dinh 8MB) tai xong
nhanh hon tuoi tho cua link. Tai tiep duoc (luu bitfield .part). Ghep xong -> kiem checksum:
- file .zip cua GitHub: kiem CRC tung muc trong zip (khop voi goc), roi giai nen.
- file truc tiep co <ten>.sha256 hoac link SHA256SUMS: so SHA-256 voi gia tri cong bo.
Chi dung thu vien chuan cua Python (chay tren Mac/Linux/Windows, khong can cai them).

Dung (qua tools/tai-nhanh.sh), hoac truc tiep:
  tai-nhanh.py --gh-run <run_id> --edition desktop --repo owner/name --out-dir DIR
  tai-nhanh.py --url https://.../file.iso --out-dir DIR
  tai-nhanh.py --self-test
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# May chu GitHub (Azure) bop toc do moi ket noi (~0.2-0.5 MB/s), nen tai nhieu luong moi nhanh.
PIECE = int(os.environ.get("BEBA_DL_PIECE", 8 * 1024 * 1024))   # moi manh 8MB
WORKERS = int(os.environ.get("BEBA_DL_WORKERS", 32))            # 32 ket noi song song
URL_TTL = 40                  # lay link moi sau ngan nay giay (link GitHub song ~60s)


def human(n: float) -> str:
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return (f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}")
        n /= 1024
    return f"{n:.1f} TB"


def pieces(total: int, size: int = PIECE) -> list[tuple[int, int]]:
    """Danh sach (offset, so_byte) chia deu total thanh cac manh <= size."""
    out = []
    off = 0
    while off < total:
        out.append((off, min(size, total - off)))
        off += size
    return out


class UrlSource:
    """Tra ve mot URL con hieu luc. Voi GitHub: tu lay link moi moi URL_TTL giay (hoac khi bi ep)."""

    def __init__(self, fetch, ttl: int = URL_TTL):
        self._fetch = fetch          # ham tra ve URL moi
        self._ttl = ttl
        self._url = None
        self._at = 0.0
        self._lock = threading.Lock()

    def get(self, force: bool = False) -> str:
        with self._lock:
            if force or self._url is None or (time.time() - self._at) > self._ttl:
                self._url = self._fetch()
                self._at = time.time()
            return self._url


def gh_signed_url(repo: str, artifact_id: str) -> str:
    """Theo chuyen huong 302 cua GitHub API de lay link tai tam (can token cua gh da dang nhap)."""
    token = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()
    if not token:
        raise RuntimeError("chua dang nhap gh (gh auth login)")
    api = f"https://api.github.com/repos/{repo}/actions/artifacts/{artifact_id}/zip"

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(api, headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    try:
        opener.open(req, timeout=30)
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307):
            return e.headers["Location"]
        raise
    raise RuntimeError("khong lay duoc link tai artifact")


def content_total(url: str) -> int:
    """Tong so byte: doc tu Content-Range cua mot GET Range bytes=0-0 (dung voi link da ky cua Azure)."""
    req = urllib.request.Request(url, headers={"Range": "bytes=0-0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        cr = r.headers.get("Content-Range")  # 'bytes 0-0/123456'
        if cr and "/" in cr:
            return int(cr.rsplit("/", 1)[1])
        return int(r.headers.get("Content-Length") or 0)


class ChunkDownloader:
    def __init__(self, src: UrlSource, out: Path, total: int, piece: int = PIECE, workers: int = WORKERS):
        self.src, self.out, self.total, self.piece, self.workers = src, out, total, piece, workers
        self.part = out.with_suffix(out.suffix + ".part")
        self.done_pieces = self._load_done()
        self.done_bytes = sum(min(piece, total - i * piece) for i in self.done_pieces)
        self.lock = threading.Lock()
        self.fd = None

    def _load_done(self) -> set[int]:
        try:
            d = json.loads(self.part.read_text())
            if d.get("total") == self.total and d.get("piece") == self.piece and self.out.exists() \
                    and self.out.stat().st_size == self.total:
                return set(d.get("done", []))
        except (OSError, ValueError):
            pass
        return set()

    def _save_done(self):
        tmp = self.part.with_suffix(".tmp")
        tmp.write_text(json.dumps({"total": self.total, "piece": self.piece, "done": sorted(self.done_pieces)}))
        os.replace(tmp, self.part)

    def _fetch_piece(self, idx: int):
        off = idx * self.piece
        length = min(self.piece, self.total - off)
        for attempt in range(6):
            url = self.src.get(force=attempt > 0)
            req = urllib.request.Request(url, headers={"Range": f"bytes={off}-{off + length - 1}"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = r.read()
                if len(data) != length:
                    continue
                os.pwrite(self.fd, data, off)
                with self.lock:
                    self.done_pieces.add(idx)
                    self.done_bytes += length
                    if len(self.done_pieces) % 16 == 0:
                        self._save_done()
                return
            except (urllib.error.URLError, OSError, TimeoutError):
                time.sleep(1 + attempt)
        raise RuntimeError(f"manh {idx} tai khong duoc sau nhieu lan thu")

    def run(self):
        self.fd = os.open(self.out, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            os.ftruncate(self.fd, self.total)
            todo = [i for i in range(len(pieces(self.total, self.piece))) if i not in self.done_pieces]
            stop = threading.Event()
            threading.Thread(target=self._progress, args=(stop,), daemon=True).start()
            with ThreadPoolExecutor(max_workers=self.workers) as ex:
                for _ in ex.map(self._fetch_piece, todo):
                    pass
            stop.set()
            with self.lock:
                self._save_done()
        finally:
            os.close(self.fd)
        if self.done_bytes < self.total:
            raise RuntimeError("tai thieu byte")
        self.part.unlink(missing_ok=True)

    def _progress(self, stop):
        last_b, last_t = self.done_bytes, time.time()
        while not stop.wait(2):
            now = time.time()
            b = self.done_bytes
            speed = (b - last_b) / (now - last_t) if now > last_t else 0
            pct = 100 * b / self.total if self.total else 0
            eta = int((self.total - b) / speed) if speed > 0 else 0
            sys.stdout.write(f"\r  {human(b)}/{human(self.total)} ({pct:4.1f}%)  {human(speed)}/s  con ~{eta//60}m{eta%60:02d}s   ")
            sys.stdout.flush()
            last_b, last_t = b, now
        sys.stdout.write("\n")


def verify_zip(path: Path) -> list[str]:
    """Kiem CRC tung muc trong zip (khop voi goc), tra ve danh sach file ben trong. Loi -> ValueError."""
    with zipfile.ZipFile(path) as z:
        bad = z.testzip()
        if bad is not None:
            raise ValueError(f"zip hong o {bad}")
        return [n for n in z.namelist() if not n.endswith("/")]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url_source: UrlSource, out: Path, piece: int = PIECE, workers: int = WORKERS) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    total = content_total(url_source.get())
    if total <= 0:
        raise RuntimeError("khong doc duoc dung luong file")
    print(f"Tai {out.name}: {human(total)}, {len(pieces(total, piece))} manh x {human(piece)}, {workers} luong")
    ChunkDownloader(url_source, out, total, piece, workers).run()
    return out


def self_test():
    assert pieces(10, 4) == [(0, 4), (4, 4), (8, 2)]
    assert pieces(8, 4) == [(0, 4), (4, 4)]
    assert pieces(0, 4) == []
    assert sum(n for _, n in pieces(2_200_000_000, PIECE)) == 2_200_000_000
    assert human(1536) == "1.5 KB" and human(0) == "0 B"
    print("self-test OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gh-run")
    ap.add_argument("--gh-release", metavar="TAG")
    ap.add_argument("--edition", default="desktop")
    ap.add_argument("--repo", default="BebaOS/bebaos-oss")
    ap.add_argument("--url")
    ap.add_argument("--url-file", help="file chua link tam, ben ngoai (Mac) ghi link moi vao lien tuc; dung kem --edition lam ten")
    ap.add_argument("--out-dir", default=str(Path.home() / "Downloads"))
    ap.add_argument("--piece", type=int, default=PIECE)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    out_dir = Path(a.out_dir).expanduser()

    if a.gh_release:
        # Tai tu Release asset: link CDN co dinh, cong khai, khong het han, kiem SHA256SUMS da cong bo.
        api = f"repos/{a.repo}/releases/tags/{a.gh_release}"
        base = subprocess.run(["gh", "api", api, "-q",
                               f'.assets[]|select(.name|test("bebaos-{a.edition}-.*\\.iso$"))|.browser_download_url'],
                              capture_output=True, text=True).stdout.strip().splitlines()
        if not base:
            sys.exit(f"Release {a.gh_release} chua co ban {a.edition}")
        url = base[0]
        name = os.path.basename(url)
        out = out_dir / name
        download(UrlSource(lambda: url, ttl=10**9), out, a.piece)
        got = sha256_file(out)
        print(f"  sha256={got}")
        sums = subprocess.run(["gh", "api", api, "-q",
                               '.assets[]|select(.name=="SHA256SUMS")|.browser_download_url'],
                              capture_output=True, text=True).stdout.strip().splitlines()
        if sums:
            try:
                with urllib.request.urlopen(sums[0], timeout=20) as r:
                    table = r.read().decode()
                want = next((ln.split()[0] for ln in table.splitlines() if ln.strip().endswith(name)), "")
                print("  checksum " + ("KHOP voi goc" if want.lower() == got else f"KHONG KHOP (cong bo {want})"))
            except Exception:
                pass
        print(f"Xong. File o: {out}")
    elif a.gh_run or a.url_file:
        if a.url_file:  # may khong co token GitHub (VPS): may khac ghi link moi vao file nay lien tuc
            src = UrlSource(lambda: Path(a.url_file).read_text().strip(), ttl=15)
        else:
            art = subprocess.run(["gh", "api", f"repos/{a.repo}/actions/runs/{a.gh_run}/artifacts",
                                  "-q", f'.artifacts[]|select(.name=="bebaos-{a.edition}-amd64-iso")|.id'],
                                 capture_output=True, text=True).stdout.strip()
            if not art:
                sys.exit(f"lan build {a.gh_run} khong co ban {a.edition}")
            src = UrlSource(lambda: gh_signed_url(a.repo, art))
        zip_path = out_dir / f"bebaos-{a.edition}.zip"
        download(src, zip_path, a.piece)
        print("Ghep xong. Kiem CRC trong zip (so voi goc)...")
        files = verify_zip(zip_path)
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(out_dir)
        zip_path.unlink(missing_ok=True)
        for f in files:
            p = out_dir / f
            print(f"  OK {f}  ({human(p.stat().st_size)})  sha256={sha256_file(p)}")
        print(f"Xong. File o: {out_dir}")
    elif a.url:
        name = os.path.basename(a.url.split("?", 1)[0]) or "download.bin"
        out = out_dir / name
        download(UrlSource(lambda: a.url, ttl=10**9), out, a.piece)
        # Neu co file checksum ben canh thi so SHA-256
        got = sha256_file(out)
        print(f"  sha256={got}")
        for suffix in (".sha256",):
            try:
                with urllib.request.urlopen(a.url + suffix, timeout=15) as r:
                    want = r.read().decode().split()[0]
                print("  checksum " + ("KHOP" if want.lower() == got else f"KHONG KHOP (cong bo {want})"))
            except Exception:
                pass
        print(f"Xong. File o: {out}")
    else:
        ap.error("can --gh-run hoac --url")


if __name__ == "__main__":
    main()
