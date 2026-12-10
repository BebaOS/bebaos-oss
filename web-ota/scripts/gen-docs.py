#!/usr/bin/env python3
"""Sinh bộ tài liệu song ngữ bebaos.io.vn/docs/ từ web-ota/docs-src/<lang>/<slug>.html.

Mỗi file nguồn chỉ là phần thân bài, dòng đầu là <h1>. Script bọc header, mục lục bên trái,
nút đổi ngôn ngữ (cùng slug), trang trước / sau và footer. Không cần thư viện ngoài.

    gen-docs.py web-ota/docs-src web-ota/www/bebaos.io.vn/docs
"""
import html, re, sys
from pathlib import Path

# Thứ tự trong mục lục. Slug giống nhau ở cả hai ngôn ngữ để nút đổi ngôn ngữ chỉ cần thay /vi/ <-> /en/.
PAGES = ["index", "download", "install", "first-boot", "desktop", "be-ba", "updates",
         "configuration", "security", "server", "downloader", "enterprise", "troubleshooting"]
UI = {
    "vi": {"docs": "Tài liệu", "log": "Thay đổi", "files": "Kho tải về", "other": "en", "other_label": "EN",
           "prev": "Trang trước", "next": "Trang sau", "toc": "Mục lục tài liệu", "edit": "Dựng trên Debian 13 (Trixie)"},
    "en": {"docs": "Docs", "log": "Changelog", "files": "Downloads", "other": "vi", "other_label": "VI",
           "prev": "Previous", "next": "Next", "toc": "Documentation", "edit": "Built on Debian 13 (Trixie)"},
}


def url(lang, slug):
    return f"/docs/{lang}/" if slug == "index" else f"/docs/{lang}/{slug}/"


def title_of(body):
    m = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S)
    if not m:
        raise SystemExit("thiếu <h1> ở dòng đầu file nguồn")
    return re.sub(r"<[^>]+>", "", m.group(1)).strip()


def render(lang, slug, body, titles):
    u = UI[lang]
    i = PAGES.index(slug)
    toc = "".join(f'<a href="{url(lang, s)}"{" aria-current=\"page\"" if s == slug else ""}>{html.escape(titles[s])}</a>'
                  for s in PAGES)
    pn = ""
    if i > 0:
        pn += f'<a class="btn ghost" href="{url(lang, PAGES[i-1])}">&larr; {html.escape(titles[PAGES[i-1]])}</a>'
    if i < len(PAGES) - 1:
        pn += f'<a class="btn ghost" href="{url(lang, PAGES[i+1])}">{html.escape(titles[PAGES[i+1]])} &rarr;</a>'
    t = html.escape(titles[slug])
    other = u["other"]
    return f'''<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{t} - BebaOS</title>
<link rel="icon" href="/bebaos-logo-3d.svg" />
<link rel="stylesheet" href="/site.css" />
<link rel="alternate" hreflang="{other}" href="{url(other, slug)}" />
</head>
<body>
<header><div class="wrap">
  <a class="logo" href="/">BEBAOS</a>
  <nav aria-label="{u["toc"]}">
    <a href="{url(lang, "index")}" aria-current="page">{u["docs"]}</a>
    <a href="/changelog/">{u["log"]}</a>
    <a href="https://ota.bebaos.io.vn/releases/">{u["files"]}</a>
  </nav>
  <a class="btn ghost" id="lang" href="{url(other, slug)}" hreflang="{other}">{u["other_label"]}</a>
</div></header>
<div class="wrap docs">
<aside class="toc"><b>{u["toc"]}</b>{toc}</aside>
<main class="doc">
{body.strip()}
<div class="pn">{pn}</div>
</main>
</div>
<footer><div class="wrap">
  <span>BebaOS · bebaos.io.vn · {u["edit"]}</span>
  <span class="mono"><a href="https://ota.bebaos.io.vn/">ota.bebaos.io.vn</a> · <a href="https://repo.bebaos.io.vn/debian/">repo.bebaos.io.vn</a></span>
</div></footer>
<script>
try {{ localStorage.setItem("bebaos-lang", "{lang}"); }} catch (e) {{ /* trình duyệt chặn lưu trữ */ }}
document.addEventListener("click", (ev) => {{
  if (!ev.target.classList.contains("copy")) return;
  const txt = ev.target.parentElement.textContent.replace(/^copy/, "").trim();
  navigator.clipboard && navigator.clipboard.writeText(txt).then(() => {{ ev.target.textContent = "✓"; setTimeout(() => ev.target.textContent = "copy", 1200); }});
}});
document.querySelectorAll("pre").forEach((p) => {{ if (!p.querySelector(".copy")) {{ const b = document.createElement("button"); b.className = "copy"; b.textContent = "copy"; p.prepend(b); }} }});
</script>
</body>
</html>
'''


def main(src: Path, out: Path):
    for lang in UI:
        bodies = {s: (src / lang / f"{s}.html").read_text(encoding="utf-8") for s in PAGES}
        titles = {s: title_of(b) for s, b in bodies.items()}
        for s, b in bodies.items():
            dst = out / lang / ("" if s == "index" else s) / "index.html"
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(render(lang, s, b, titles), encoding="utf-8")
    (out / "index.html").write_text('''<!DOCTYPE html>
<html lang="vi"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>BebaOS Docs / Tài liệu</title><link rel="icon" href="/bebaos-logo-3d.svg"><link rel="stylesheet" href="/site.css">
<script>
let l = null; try { l = localStorage.getItem("bebaos-lang"); } catch (e) { /* bỏ qua */ }
l = l || ((navigator.language || "vi").startsWith("vi") ? "vi" : "en");
location.replace("/docs/" + l + "/");
</script></head>
<body><main class="wrap narrow"><h1 class="page-h1">BebaOS</h1>
<p><a class="btn" href="/docs/vi/">Tài liệu tiếng Việt</a> <a class="btn" href="/docs/en/">English documentation</a></p></main></body></html>
''', encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
