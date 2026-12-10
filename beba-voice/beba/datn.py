"""Nối dự án d-a-t-n của anh (máy chủ FastAPI riêng, mặc định 127.0.0.1:8000):
- BSI (Behavioral Stress Index): mức BỒN CHỒN quan sát được qua cử động tay chân. KHÔNG phải phát hiện tội phạm.
- Đọc biển số xe (fast-alpr, chuẩn hoá biển Việt Nam).
- Đo vóc dáng (độ lệch vai / hông, tỉ lệ vai trên hông, chân trên chiều cao)."""
from .net import Service

NOTE_BSI = ("Chỉ số này đo mức bồn chồn quan sát được qua cử động, không phải chẩn đoán "
            "và không suy ra hành vi phạm tội; người trực cần xem lại trước khi xử lý")
BODY = {"shoulder_tilt": ("độ lệch vai", " độ"), "hip_tilt": ("độ lệch hông", " độ"),
        "vai_tren_hong": ("tỉ lệ vai trên hông", ""), "chan_tren_chieu_cao": ("tỉ lệ chân trên chiều cao", "")}


def _num(x) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",") if isinstance(x, (int, float)) else str(x)


def summarize_events(evs: list[dict]) -> str:
    if not evs:
        return "hiện chưa có cảnh báo bồn chồn nào ạ"
    lines = [f"lúc {e.get('time', '?')} ở {e.get('source', 'camera')}, mức {_num(e.get('bsi', 0))}"
             + (f": {e['description']}" if e.get("description") else "") for e in evs[:3]]
    return f"có {len(evs)} cảnh báo gần đây. " + "; ".join(lines) + f". Lưu ý: {NOTE_BSI}"


def summarize_plates(plates: list[dict]) -> str:
    seen = [p for p in plates if p.get("bien_so")]
    if not seen:
        return "em chưa đọc được biển số nào rõ ràng ạ (biển cần rộng khoảng 90 điểm ảnh trở lên)"
    items = [f"{p.get('loai', 'xe')} biển {p['bien_so']} lúc {p.get('time', '?')}" for p in seen[:5]]
    return f"em đọc được {len(seen)} biển số: " + "; ".join(items)


def summarize_body(report: dict) -> str:
    rel = report.get("do_tin_cay") or {}
    body = report.get("body")
    if not body:
        why = "; ".join(rel.get("ly_do") or []) or "ảnh chưa thấy đủ vai, hông và cổ chân"
        return f"em chưa đo được vóc dáng: {why}"
    parts = [f"{BODY.get(k, (k, ''))[0]} {_num(v)}{BODY.get(k, (k, ''))[1]}" for k, v in body.items()]
    out = "kết quả đo vóc dáng: " + ", ".join(parts) + f". Độ tin cậy: {rel.get('muc', 'chưa rõ')}"
    return out + (f". {report['luu_y']}" if report.get("luu_y") else "")


class Datn:
    def __init__(self, cfg: dict):
        self.svc = Service("datn", cfg, "/api/health")

    def watch(self, source: str, name: str, mode: str = "behavior") -> dict:
        """mode: behavior (BSI) hoặc traffic (biển số). source: chỉ số webcam hoặc địa chỉ rtsp."""
        return self.svc.post_multipart("/api/sources", {"value": source, "name": name, "mode": mode, "realtime": "true"})

    def events(self, limit: int = 5) -> list[dict]:
        return self.svc.get(f"/api/events?limit={limit}")

    def plates(self, limit: int = 10) -> list[dict]:
        return self.svc.get(f"/api/traffic?limit={limit}")

    def body(self, jpegs: list[bytes], name: str = "khach") -> dict:
        files = [("files", f"goc_{i + 1}.jpg", j, "image/jpeg") for i, j in enumerate(jpegs)]
        return self.svc.post_multipart("/api/face", {"name": name, "focus": "body"}, files, timeout=300)
