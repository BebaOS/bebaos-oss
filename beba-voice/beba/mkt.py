"""Quản lý phòng MKT qua Omni MKT Studio (máy chủ Node riêng, mặc định 127.0.0.1:3000).
Cố ý KHÔNG gọi /api/settings (ghi khoá API) và /api/voices (nhân bản giọng)."""
import json
import time
import urllib.request
from datetime import datetime
from urllib.parse import urlencode

from .net import Service, auth_header
from .text import fold

STATUS = {"ceo": "CEO đang lên kế hoạch", "awaiting_approval": "chờ anh duyệt kế hoạch", "running": "đang sản xuất",
          "review": "chờ anh duyệt video", "done": "đã xong", "error": "bị lỗi"}
NOTIFY = ("awaiting_approval", "review", "error", "done")


def _title(j: dict) -> str:
    t = (j.get("title") or "").strip()
    return f"\"{t[:50]}\"" + (f" của khách {j['client']}" if j.get("client") else "") if t else f"đơn {j.get('id', '')}"


def summarize(jobs: list[dict], today: str | None = None) -> str:
    if not jobs:
        return "phòng MKT chưa có đơn nào ạ"
    today = today or datetime.now().strftime("%Y-%m-%d")
    count: dict[str, int] = {}
    for j in jobs:
        count[j.get("status", "?")] = count.get(j.get("status", "?"), 0) + 1
    parts = [f"{n} đơn {STATUS.get(s, s)}" for s, n in count.items()]
    new = sum(1 for j in jobs if str(j.get("createdAt", "")).startswith(today))
    out = f"phòng MKT có {len(jobs)} đơn: " + ", ".join(parts) + f". Hôm nay có {new} đơn mới"
    wait = [j for j in jobs if j.get("status") in ("awaiting_approval", "review", "error")]
    if wait:
        out += ". Cần anh xử lý: " + "; ".join(f"{_title(j)} {STATUS[j['status']]}" for j in wait[:3])
    return out


def changes(old: dict[str, str], jobs: list[dict]) -> list[dict]:
    """Đơn vừa chuyển sang trạng thái cần báo anh (so với lần kiểm tra trước)."""
    return [j for j in jobs if j.get("status") in NOTIFY and old.get(j.get("id")) != j.get("status")]


def announce(j: dict) -> str:
    return f"Dạ thưa anh, đơn {_title(j)} {STATUS.get(j.get('status'), j.get('status'))} rồi ạ."


def sse_jobs(lines):
    """Đọc luồng /api/events của Omni (SSE): mỗi dòng "data: {...}" là một đơn vừa lưu."""
    for raw in lines:
        line = (raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw).strip()
        if line.startswith("data:"):
            try:
                yield json.loads(line[5:])
            except ValueError:
                continue


def morning_due(now: time.struct_time, hour: int, done: str) -> bool:
    """Báo cáo sáng một lần mỗi ngày, lúc đầu tiên Bé Ba chạy trong khoảng từ `hour` giờ tới trưa."""
    return hour <= now.tm_hour < 12 and done != time.strftime("%Y-%m-%d", now)


def find_client(clients: list[dict], text: str) -> dict | None:
    """Khách nào được nhắc tên trong câu (để tra bộ nhớ MKT đúng luật tách khách)."""
    f = fold(text)
    return next((c for c in clients if c.get("ten") and fold(c["ten"]) in f), None)


def latest_plan(job: dict) -> str:
    msgs = [m for m in job.get("messages", []) if m.get("role") != "user" and m.get("text")]
    return msgs[-1]["text"].strip()[:700] if msgs else "CEO chưa gửi kế hoạch"


class Mkt:
    def __init__(self, cfg: dict):
        self.svc = Service("omni_mkt", cfg, "/api/state")

    def jobs(self) -> list[dict]:
        return sorted(self.svc.get("/api/state").get("jobs", []), key=lambda j: j.get("createdAt", ""), reverse=True)

    def job(self, jid: str) -> dict:
        return self.svc.get(f"/api/jobs/{jid}")

    def order(self, text: str) -> dict:
        return self.svc.post_json("/api/command", {"text": text}, timeout=120)

    def approve(self, jid: str):
        return self.svc.post_json(f"/api/jobs/{jid}/approve", {}, timeout=120)

    def events(self):
        """Nghe sự kiện trực tiếp. Omni gửi "ping" 20 giây một lần, nên 60 giây im lặng là mất luồng."""
        req = urllib.request.Request(self.svc.url + "/api/events", headers=auth_header(self.svc.auth))
        with urllib.request.urlopen(req, timeout=60) as r:
            yield from sse_jobs(r)

    def overview(self) -> dict:
        return self.svc.get("/api/beba")

    def memory(self, q: str, client: str = "") -> dict:
        return self.svc.get("/api/beba/memory?" + urlencode({"q": q, **({"client": client} if client else {})}))

    def waiting(self) -> dict | None:
        return next((j for j in self.jobs() if j.get("status") == "awaiting_approval"), None)
