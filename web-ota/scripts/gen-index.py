#!/usr/bin/env python3
"""Tạo trang thư mục tĩnh (index.html) cho ota.bebaos.io.vn và repo.bebaos.io.vn.

Người dùng duyệt như một kho file: tự chọn ISO, gói .deb, chữ ký .sig, SHA256SUMS, khóa công khai.
Mỗi file kèm kích thước, ngày, SHA-256 (đọc từ SHA256SUMS cùng thư mục nếu có, không thì tính và nhớ đệm).

    gen-index.py /www/wwwroot/ota.bebaos.io.vn  --title "BebaOS OTA"
    gen-index.py /www/wwwroot/repo.bebaos.io.vn --title "BebaOS APT" --skip conf --skip db
"""
import argparse, hashlib, html, json, os, time
from pathlib import Path

CSS = """body{margin:0;background:#02060c;color:#dff7ff;font:14px/1.6 "JetBrains Mono",ui-monospace,Menlo,monospace}
main{max-width:1100px;margin:0 auto;padding:28px 20px 60px}a{color:#34e7ff;text-decoration:none}a:hover{text-decoration:underline}
h1{font-size:18px;letter-spacing:2px;margin:0 0 4px}.crumb{color:#8fb0c2;margin-bottom:18px;word-break:break-all}
.note{border:1px solid rgba(52,231,255,.22);border-radius:6px;padding:10px 14px;color:#8fb0c2;margin:0 0 18px;font-size:13px}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:7px 10px;border-bottom:1px solid rgba(52,231,255,.12);vertical-align:top}
th{color:#8fb0c2;font-weight:500;font-size:12px;letter-spacing:1px}td.n{white-space:nowrap}td.s,td.d{color:#8fb0c2;white-space:nowrap}
td.h{color:#6f8fa0;font-size:11px;word-break:break-all}.sig{margin-left:8px;font-size:12px;color:#ffb547}
tr:hover td{background:rgba(52,231,255,.04)}footer{margin-top:26px;color:#6f8fa0;font-size:12px}"""


def human(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024


def sums_in(d: Path):
    """SHA-256 đã công bố trong SHA256SUMS của thư mục (tên file tương đối với thư mục đó)."""
    out = {}
    f = d / "SHA256SUMS"
    if f.is_file():
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            parts = line.split(maxsplit=1)
            if len(parts) == 2:
                out[parts[1].lstrip("*").removeprefix("./")] = parts[0]
    return out


class Cache:  # nhớ đệm SHA-256 theo (đường dẫn, kích thước, mtime) để không băm lại ISO vài GB mỗi lần
    def __init__(self, path: Path):
        self.path = path
        try:
            self.data = json.loads(path.read_text())
        except (OSError, ValueError):
            self.data = {}

    def sha(self, f: Path):
        st = f.stat()
        key = str(f)
        hit = self.data.get(key)
        if hit and hit[0] == st.st_size and hit[1] == int(st.st_mtime):
            return hit[2]
        h = hashlib.sha256()
        with f.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        self.data[key] = [st.st_size, int(st.st_mtime), h.hexdigest()]
        return h.hexdigest()

    def save(self):
        self.path.write_text(json.dumps(self.data))


def page(root: Path, d: Path, title: str, skip: set, cache: Cache, notes: dict):
    rel = d.relative_to(root).as_posix()
    rel = "" if rel == "." else rel
    entries = sorted((e for e in d.iterdir() if not e.name.startswith(".") and e.name != "index.html" and e.name not in skip),
                     key=lambda e: (not e.is_dir(), e.name.lower()))
    names = {e.name for e in entries}
    published = sums_in(d)
    rows = []
    if rel:
        rows.append('<tr><td class="n"><a href="../">../</a></td><td class="s"></td><td class="d"></td><td class="h"></td></tr>')
    for e in entries:
        if e.name.endswith(".sig") and e.name[:-4] in names:
            continue  # chữ ký hiện cạnh file gốc
        st = e.stat()
        date = time.strftime("%Y-%m-%d %H:%M", time.gmtime(st.st_mtime))
        q = html.escape(e.name)
        if e.is_dir():
            link = f'<a href="{q}/">{q}/</a>' + (' <span class="sig">→ ' + html.escape(os.readlink(e)) + '</span>' if e.is_symlink() else "")
            rows.append(f'<tr><td class="n">{link}</td><td class="s">-</td><td class="d">{date}</td><td class="h"></td></tr>')
            continue
        sig = f'<a class="sig" href="{q}.sig">.sig</a>' if e.name + ".sig" in names else ""
        big = e.suffix in (".iso", ".deb", ".img", ".qcow2", ".xz", ".gz")
        sha = published.get(e.name) or (cache.sha(e) if big else "")
        rows.append(f'<tr><td class="n"><a href="{q}">{q}</a>{sig}</td><td class="s">{human(st.st_size)}</td>'
                    f'<td class="d">{date}</td><td class="h">{sha}</td></tr>')
    note = notes.get(rel, notes.get("*", ""))
    (d / "index.html").write_text(f"""<!DOCTYPE html><html lang="vi"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)} /{html.escape(rel)}</title>
<style>{CSS}</style></head><body><main>
<h1>{html.escape(title)}</h1><div class="crumb">/{html.escape(rel)}</div>
{f'<p class="note">{note}</p>' if note else ''}
<table><thead><tr><th>TÊN</th><th>KÍCH THƯỚC</th><th>NGÀY (UTC)</th><th>SHA-256</th></tr></thead><tbody>
{''.join(rows)}
</tbody></table>
<footer>Kiểm chữ ký: <code>gpg --verify SHA256SUMS.sig SHA256SUMS</code> rồi <code>sha256sum -c --ignore-missing SHA256SUMS</code>.
Khóa công khai: <a href="https://ota.bebaos.io.vn/keys/">ota.bebaos.io.vn/keys/</a>. Giới thiệu và hướng dẫn: <a href="https://bebaos.io.vn">bebaos.io.vn</a></footer>
</main></body></html>
""", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--title", default="BebaOS")
    ap.add_argument("--skip", action="append", default=[])
    ap.add_argument("--note", action="append", default=[], help="thư_mục=ghi chú (HTML), dùng * cho mọi thư mục")
    a = ap.parse_args()
    root = Path(a.root).resolve()
    cache = Cache(root / ".sha256cache.json")
    notes = dict(n.split("=", 1) for n in a.note)
    for dirpath, dirnames, _ in os.walk(root, followlinks=False):
        dirnames[:] = [x for x in dirnames if not x.startswith(".") and x not in a.skip]
        page(root, Path(dirpath), a.title, set(a.skip), cache, notes)
    cache.save()


if __name__ == "__main__":
    main()
