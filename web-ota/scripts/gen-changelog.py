#!/usr/bin/env python3
"""Sinh trang tĩnh bebaos.io.vn/changelog/index.html từ data/<edition>/releases.json và changelog/<version>.md.

    gen-changelog.py <site>/data <site>/changelog
"""
import html, json, re, sys
from pathlib import Path

NAMES = {"desktop": "BebaOS Desktop", "server": "BebaOS Server Minimal"}
TYPES = {"patch": "bản vá", "minor": "tính năng", "major": "bản lớn"}


def bullets(md: str):
    """Changelog chỉ dùng gạch đầu dòng; `code` thành <code>, còn lại là chữ thuần (đã escape)."""
    items = [l[2:].strip() for l in md.splitlines() if l.startswith("- ")]
    return "".join("<li>" + re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(i)) + "</li>" for i in items)


def main(data_dir: Path, out_dir: Path):
    blocks = []
    for f in sorted(data_dir.glob("*/releases.json")):
        ed = f.parent.name
        rels = json.loads(f.read_text(encoding="utf-8")).get("releases", [])
        blocks.append(f'<h2 id="{html.escape(ed)}">{html.escape(NAMES.get(ed, ed))}</h2>')
        for i, r in enumerate(rels):
            v = r["version"]
            md = out_dir / f"{v}.md"
            body = bullets(md.read_text(encoding="utf-8")) if md.is_file() else ""
            badges = f'<span class="badge t-{html.escape(r.get("type", ""))}">{html.escape(TYPES.get(r.get("type"), r.get("type", "")))}</span>'
            if i == 0:
                badges += ' <span class="badge latest">mới nhất</span>'
            if r.get("requires_reboot"):
                badges += ' <span class="d">⟳ cần khởi động lại</span>'
            links = "".join(f'<a class="btn ghost" href="{html.escape(u)}">{t}</a>' for t, u in
                            (("Thư mục tải", r.get("folder")), ("Gói .deb", r.get("deb_url")), ("ISO", r.get("iso_url"))) if u)
            blocks.append(f'''<article class="rel" id="v{html.escape(v)}"><div class="head"><span class="v">{html.escape(v)}</span>{badges}
<span class="d">{html.escape(r.get("date") or "")}</span></div>
<p class="small">{html.escape(r.get("advisory") or "")}</p>{f"<ul>{body}</ul>" if body else ""}
<div class="links">{links}</div></article>''')
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(f'''<!DOCTYPE html>
<html lang="vi"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Thay đổi qua các phiên bản - BebaOS</title><link rel="icon" href="/bebaos-logo-3d.svg"><link rel="stylesheet" href="/site.css"></head>
<body><header><div class="wrap"><a class="logo" href="/">BEBAOS</a><nav aria-label="Mục lục">
<a href="/docs/">Tài liệu</a><a href="/changelog/" aria-current="page">Thay đổi</a><a href="https://ota.bebaos.io.vn/releases/">Kho tải về</a></nav></div></header>
<main class="wrap narrow"><h1 class="page-h1">Thay đổi qua các phiên bản</h1>
<p class="sub">Bản vá và bản tính năng tự cài trong nền. Bản lớn cài xong máy nhắc khởi động lại. File tải, chữ ký và SHA-256 của từng bản ở <a href="https://ota.bebaos.io.vn/releases/">ota.bebaos.io.vn/releases/</a>.</p>
{"".join(blocks) or '<p class="small">Chưa có bản phát hành.</p>'}
</main><footer><div class="wrap"><span>BebaOS · bebaos.io.vn</span><span class="mono"><a href="https://ota.bebaos.io.vn/">ota.bebaos.io.vn</a></span></div></footer></body></html>
''', encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
