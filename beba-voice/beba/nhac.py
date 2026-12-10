"""Nhắc việc, hẹn giờ, báo thức. Lưu ở vault/nhac_viec.json nên tắt Bé Ba mở lại vẫn còn.

Hiểu các kiểu nói: "nhắc anh 3 giờ chiều gọi khách", "nhắc anh sau 20 phút tắt bếp", "hẹn giờ 10 phút",
"báo thức 6 giờ 30 sáng mai", "nhắc anh lúc 15:45 họp", "7 giờ rưỡi tối".
"""
import json
import re
import time
from datetime import datetime, timedelta
from pathlib import Path

from .text import fold

_UNIT = {"giay": 1, "phut": 60, "tieng": 3600, "gio": 3600}


def parse_when(text: str, now: datetime) -> tuple[datetime | None, str]:
    """Câu nói -> (lúc nào, phần việc còn lại). Không có giờ thì (None, câu)."""
    f = fold(text).replace(",", " ")
    # sau 10 phút / 1 tiếng rưỡi / 30 giây (nữa)
    m = re.search(r"\b(?:sau|trong)?\s*(\d+)\s*(giay|phut|tieng|gio)(\s+ruoi)?(\s+nua)?\b", f)
    # "3 giờ" là giờ trong ngày; "sau 3 giờ", "3 giờ nữa", "10 phút", "1 tiếng" là khoảng thời gian
    rel = m and (m.group(0).strip().startswith(("sau", "trong")) or m.group(4) or m.group(2) != "gio")
    if m and rel and not re.search(r"\d+\s*(gio|h)\s*\d", f[m.start():m.end() + 4]):
        sec = int(m.group(1)) * _UNIT[m.group(2)] + (_UNIT[m.group(2)] // 2 if m.group(3) else 0)
        return now + timedelta(seconds=sec), _rest(text, f, m)
    # 3 giờ 15 (phút) chiều / 15:45 / 7h30 / 7 giờ rưỡi tối / 6 giờ kém 15
    m = re.search(r"\b(\d{1,2})\s*(?:gio|h|:)\s*(\d{1,2})?\s*(?:phut)?\s*(ruoi|kem\s*\d{1,2})?"
                  r"\s*(sang|trua|chieu|toi|dem)?\s*(mai|ngay mai)?\b", f)
    if not m:
        return None, text
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3) == "ruoi":
        mi = 30
    elif m.group(3):
        h, mi = h - 1, 60 - int(m.group(3).split()[-1].replace("kem", "") or 0)
    part = m.group(4) or (re.search(r"\b(sang|trua|chieu|toi|dem)\b", f) or [None, None])[1]
    if part in ("chieu", "toi") and h < 12:
        h += 12
    elif part == "trua" and h < 6:
        h += 12
    elif part == "dem" and h == 12:
        h = 0
    if not (0 <= h < 24 and 0 <= mi < 60):
        return None, text
    when = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    if m.group(5) or "ngay mai" in f or re.search(r"\bmai\b", f):
        when += timedelta(days=1)
    elif when <= now:
        # "3 giờ" lúc 14h mà không nói sáng/chiều: hiểu là 15h; đã qua hẳn thì là ngày mai
        when = when + timedelta(hours=12) if not part and h < 12 and when + timedelta(hours=12) > now else when + timedelta(days=1)
    return when, _rest(text, f, m)


def _rest(text: str, f: str, m) -> str:
    """Bỏ phần giờ giấc và chữ thừa, còn lại là việc cần nhắc (giữ dấu tiếng Việt từ câu gốc)."""
    out = (text[:m.start()] + " " + text[m.end():]) if len(text) == len(f) else re.sub(r"\d", "", text)
    out = re.sub(r"(?i)\b(lúc|vào|sau|nữa|ngày mai|mai|sáng|trưa|chiều|tối|đêm)\b", " ", out)
    return " ".join(out.split()).strip(" ,.:;") or ""


def say_time(when: datetime, now: datetime) -> str:
    day = "" if when.date() == now.date() else " ngày mai" if when.date() == (now + timedelta(days=1)).date() else when.strftime(" ngày %d/%m")
    h = when.hour
    part = "sáng" if h < 11 else "trưa" if h < 13 else "chiều" if h < 18 else "tối"
    h12 = h if h <= 12 else h - 12
    return f"{h12} giờ" + (f" {when.minute} phút" if when.minute else "") + f" {part}{day}"


class Reminders:
    def __init__(self, vault: Path):
        self.path = Path(vault) / "nhac_viec.json"
        try:
            self.items = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.items = []

    def _save(self):
        self.path.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), encoding="utf-8")

    def add(self, kind: str, text: str, now: datetime | None = None) -> str:
        now = now or datetime.now()
        when, what = parse_when(text, now)
        if not when:
            return {"nhac": "anh muốn em nhắc lúc mấy giờ, hoặc sau bao lâu ạ",
                    "hen_gio": "anh hẹn giờ bao lâu ạ, ví dụ hẹn giờ 10 phút",
                    "bao_thuc": "anh đặt báo thức lúc mấy giờ ạ"}[kind]
        if kind == "nhac" and not what:
            return "anh muốn em nhắc việc gì ạ"
        self.items.append({"id": int(time.time() * 1000), "luc": when.isoformat(timespec="seconds"), "loai": kind, "viec": what})
        self._save()
        left = int((when - now).total_seconds())
        if kind == "hen_gio" or left < 3600 and kind != "bao_thuc":
            span = f"{left // 60} phút" if left >= 60 else f"{left} giây"
            return f"em sẽ báo anh sau {span}" + (f": {what}" if kind == "nhac" else "")
        if kind == "bao_thuc":
            return f"em đặt báo thức {say_time(when, now)} rồi ạ"
        return f"{say_time(when, now)} em nhắc anh {what}"

    def due(self, now: datetime | None = None) -> list[dict]:
        now = now or datetime.now()
        hit = [r for r in self.items if datetime.fromisoformat(r["luc"]) <= now]
        if hit:
            self.items = [r for r in self.items if r not in hit]
            self._save()
        return hit

    def listing(self, now: datetime | None = None) -> str:
        now = now or datetime.now()
        if not self.items:
            return "hiện không có nhắc việc hay báo thức nào ạ"
        rs = sorted(self.items, key=lambda r: r["luc"])
        return "em đang giữ " + "; ".join(
            f"{say_time(datetime.fromisoformat(r['luc']), now)}: " + (r["viec"] or {"hen_gio": "hết giờ hẹn", "bao_thuc": "báo thức"}[r["loai"]])
            for r in rs[:5])

    def clear(self) -> str:
        n, self.items = len(self.items), []
        self._save()
        return f"em đã huỷ {n} nhắc việc và báo thức" if n else "không có gì để huỷ ạ"


def announce(r: dict) -> str:
    if r["loai"] == "bao_thuc":
        return f"Dạ, tới giờ báo thức rồi anh ơi" + (f": {r['viec']}" if r["viec"] else "") + "."
    if r["loai"] == "hen_gio":
        return "Dạ, hết giờ hẹn rồi anh ơi."
    return f"Dạ, em nhắc anh: {r['viec']}."
