"""Bộ nhớ dài hạn = vault Obsidian (Markdown + [[liên kết]]), tìm kiếm bằng BM25."""
import ast
import json
import math
import os
import shutil
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path

from .text import nfc, slug, tokens

HUB = "Bé Ba"
SUBS = ("sessions", "handoffs", "facts", "learned", "pending", "people")
SEARCHED = ("facts", "learned", "handoffs", "people")  # "pending" chưa duyệt thì KHÔNG được dùng để trả lời


SKIP_DIRS = {".venv", "venv", "node_modules", ".git", "__pycache__", "data", ".obsidian", "outputs",
             "Thư viện hình & clip", "Thư viện nhạc", "graphify-out"}


def external_docs(paths) -> list[Path]:
    """File .md và .py trong các thư mục kiến thức ngoài (bỏ qua môi trường ảo, dữ liệu, media)."""
    out = []
    for root in map(Path, paths):
        if root.is_file():
            out.append(root)
            continue
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
            out += [Path(d) / f for f in files if f.endswith((".md", ".py"))]
    return out


def doc_text(path: Path) -> str:
    if path.stat().st_size > 300_000:
        return ""
    t = path.read_text(encoding="utf-8", errors="ignore")
    if path.suffix == ".py":
        try:
            return ast.get_docstring(ast.parse(t)) or ""
        except SyntaxError:
            return ""
    return _body_text(t)


def _body_text(t: str) -> str:
    if t.startswith("---"):
        end = t.find("\n---", 3)
        if end > 0:
            t = t[end + 4:]
    return t


def _now():
    return datetime.now()


def _body(path: Path) -> str:
    return _body_text(path.read_text(encoding="utf-8"))


class Memory:
    def __init__(self, vault: Path, start_session: bool = True, extra=()):
        self.vault = Path(vault)
        self.extra = list(extra)  # thư mục kiến thức của dự án khác: chỉ đọc
        for s in SUBS:
            (self.vault / s).mkdir(parents=True, exist_ok=True)
        hub = self.vault / f"{HUB}.md"
        if not hub.exists():
            hub.write_text(f"# {HUB}\n\nLõi bộ nhớ của {HUB}. Mọi ghi chú đều liên kết về đây.\n", encoding="utf-8")
        self.turns: list[tuple[str, str]] = []
        self.session = None
        if start_session:
            self.session = self._note("sessions", _now().strftime("%Y-%m-%d_%H%M%S"), "", {"type": "session"})

    def _note(self, sub: str, name: str, body: str, meta: dict) -> Path:
        path = self.vault / sub / f"{name}.md"
        i = 2
        while path.exists():
            path = self.vault / sub / f"{name}-{i}.md"
            i += 1
        meta = {"created": _now().isoformat(timespec="seconds"), **meta}
        head = "---\n" + "".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in meta.items()) + "---\n"
        path.write_text(head + nfc(body) + f"\n\nThuộc: [[{HUB}]]\n", encoding="utf-8")
        return path

    # ---------- nhật ký phiên ----------
    def log(self, role: str, text: str):
        text = " ".join(nfc(text).split())
        self.turns.append((role, text))
        if self.session:
            with self.session.open("a", encoding="utf-8") as f:
                f.write(f"- **{role}** ({_now():%H:%M}): {text}\n")

    # ---------- ghi nhớ / dạy ----------
    def remember(self, fact: str, source: str = "anh") -> Path:
        return self._note("facts", f"{_now():%Y%m%d}-{slug(fact)}", f"{fact}\n\nNguồn: {source}", {"type": "fact", "source": source})

    # ---------- bàn giao phiên ----------
    def write_handoff(self, summary: str) -> Path:
        link = f"[[{self.session.stem}]]" if self.session else ""
        return self._note("handoffs", f"{_now():%Y-%m-%d_%H%M}", f"{summary}\n\nPhiên gốc: {link}", {"type": "handoff"})

    def latest_handoff(self) -> str:
        notes = sorted((self.vault / "handoffs").glob("*.md"))
        return _body(notes[-1]).strip() if notes else ""

    # ---------- tự học có kiểm soát ----------
    def add_pending(self, title: str, body: str, meta: dict) -> Path:
        return self._note("pending", f"{_now():%Y%m%d}-{slug(title)}", body, {"type": "learned", **meta})

    def queue_topic(self, topic: str) -> bool:
        q = self.vault / "learn_queue.md"
        text = q.read_text(encoding="utf-8") if q.exists() else "# Hàng đợi tự học\n\n"
        topic = " ".join(nfc(topic).split())
        if not topic or f"] {topic}\n" in text:
            return False
        q.write_text(text + f"- [ ] {topic}\n", encoding="utf-8")
        return True

    def pending(self) -> list[Path]:
        return sorted((self.vault / "pending").glob("*.md"))

    def approve(self, name: str = "all") -> list[Path]:
        moved = []
        for p in self.pending():
            if name in ("all", "tat ca", "tất cả") or name.lower() in p.stem:
                dest = self.vault / "learned" / p.name
                shutil.move(str(p), dest)
                moved.append(dest)
        return moved

    # ---------- truy xuất (RAG) ----------
    def _chunks(self):
        for sub in SEARCHED:
            for p in (self.vault / sub).glob("*.md"):
                for para in _body(p).split("\n\n"):
                    if para.strip() and not para.startswith(("Thuộc:", "Phiên gốc:")):
                        yield p, para.strip()
        for p in external_docs(self.extra):
            for para in doc_text(p).split("\n\n"):
                if len(para.strip()) > 20:
                    yield p, para.strip()

    def search(self, query: str, k: int = 4, k1: float = 1.5, b: float = 0.75) -> list[tuple[float, Path, str]]:
        docs = [(p, t, tokens(t)) for p, t in self._chunks()]
        q = set(tokens(query))
        if not docs or not q:
            return []
        n = len(docs)
        avg = sum(len(d[2]) for d in docs) / n
        df = Counter(w for d in docs for w in set(d[2]))
        scored = []
        for p, t, toks in docs:
            tf = Counter(toks)
            s = sum(
                math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5)) * tf[w] * (k1 + 1)
                / (tf[w] + k1 * (1 - b + b * len(toks) / avg))
                for w in q if w in tf
            )
            if s > 0:
                scored.append((s, p, t))
        return sorted(scored, key=lambda x: -x[0])[:k]

    def graph_context(self, query: str, budget: int = 600) -> str:
        """Ngữ cảnh từ đồ thị tri thức graphify (nếu đã build cho vault)."""
        graph = self.vault / "graphify-out" / "graph.json"
        if not graph.exists() or not shutil.which("graphify"):
            return ""
        try:
            r = subprocess.run(["graphify", "query", query, "--budget", str(budget), "--graph", str(graph)],
                               capture_output=True, text=True, timeout=15)
            return r.stdout.strip() if r.returncode == 0 else ""
        except (OSError, subprocess.TimeoutExpired):
            return ""
