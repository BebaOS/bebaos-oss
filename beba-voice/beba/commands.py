import difflib

from .text import fold, nfc

WAKE = ("be ba", "be 3", "bebe ba", "hey ba", "baby ba", "bo ba")  # "Bớ Ba": Whisper nghe lệch chữ "Bé"

# Thứ tự quan trọng: cụm dài/cụ thể đặt trước ("cho duyet" trước "duyet")
COMMANDS = [
    # giai đoạn A (26/11): đặt đầu bảng vì "đây là màu gì" không phải "đây là <tên người>"
    ("remind_list", ("nhac viec gi", "danh sach nhac viec", "co nhac gi khong", "co nhac gi", "co bao thuc nao khong")),
    ("remind_clear", ("huy nhac viec", "huy nhac", "xoa nhac", "huy bao thuc", "huy hen gio")),
    ("remind", ("nho nhac anh", "nhac anh", "nhac em", "nhac toi", "remind me")),
    ("timer", ("hen gio", "dat gio", "bam gio", "set a timer")),
    ("alarm", ("dat bao thuc", "bao thuc", "set an alarm")),
    ("color", ("day la mau gi", "cai nay mau gi", "mau gi day", "mau gi", "nhin mau", "what color")),
    ("screen_read", ("doc man hinh", "doc giup man hinh", "tren man hinh co gi", "man hinh co gi", "read the screen")),
    ("status", ("tinh trang may", "may the nao roi", "kiem tra may", "pin con bao nhieu", "pin bao nhieu",
                "may co on khong", "system status")),
    # giai đoạn B (26/11)
    ("weather", ("du bao thoi tiet", "thoi tiet", "troi co mua khong", "hom nay troi", "ngay mai troi", "nhiet do",
                 "what's the weather", "weather")),
    ("calendar", ("hom nay anh co lich gi", "hom nay co lich gi", "lich hom nay", "ngay mai co lich gi", "lich ngay mai",
                  "co hen gi", "lich hen", "my calendar")),
    ("web_answer", ("tra nhanh", "tim nhanh", "hoi mang", "tin tuc", "gia vang", "ty gia", "gia xang", "gia bitcoin",
                    "ket qua bong da", "news")),
    # nhận / nhớ mặt đặt trước "ghi nhớ" để "ghi nhớ khuôn mặt anh" không thành ghi chú chữ
    ("who", ("day la ai", "ai day", "ai vay", "nguoi nay la ai", "nguoi truoc camera la ai", "nguoi trong hinh la ai",
             "nguoi em dang nhin thay la ai", "nguoi em dang thay la ai", "em dang thay ai", "em thay ai", "do la ai",
             "ai dang dung truoc camera", "who is this")),
    ("enroll", ("ghi nho hinh anh cua anh", "ghi nho khuon mat", "ghi nho mat", "nho hinh anh cua anh", "nho khuon mat",
                "nho mat", "hoc mat", "day la", "this is")),
    ("person_note", ("ghi nho ve", "nho ve", "remember about")),
    ("remember", ("ghi nho", "nho giup", "remember")),
    ("guard_on", ("bat che do coi nha", "coi nha giup", "trong nha giup", "guard on")),
    ("guard_off", ("tat che do coi nha", "thoi coi nha", "guard off")),
    ("mkt_approve_confirm", ("xac nhan duyet don",)),
    ("mkt_approve", ("duyet don mkt", "duyet don")),
    ("mkt_clients", ("khach hang phong mkt", "khach hang mkt", "phong mkt co khach nao")),
    ("mkt_ask", ("hoi phong mkt", "hoi bo nho mkt", "bo nho mkt")),
    ("mkt_report", ("bao cao phong mkt", "bao cao mkt", "tinh hinh phong mkt", "tinh hinh mkt",
                    "kiem tra cong viec tai phong mkt", "kiem tra cong viec phong mkt", "kiem tra phong mkt",
                    "cong viec phong mkt", "phong mkt the nao", "phong mkt sao roi")),
    ("mkt_order", ("giao viec cho phong mkt", "giao viec mkt", "len don mkt", "tao don mkt")),
    ("mkt_plan", ("ke hoach don moi nhat", "ke hoach mkt", "doc ke hoach")),
    ("math", ("tinh giup anh", "tinh giup", "tinh", "giai phuong trinh", "dao ham", "tich phan", "calculate")),
    ("datn_events", ("canh bao hanh vi", "co canh bao gi khong", "co canh bao gi")),
    ("datn_watch", ("theo doi hanh vi", "phan tich hanh vi")),
    ("datn_plates", ("doc bien so", "bien so xe")),
    ("datn_body", ("phan tich voc dang", "do voc dang")),
    ("learn", ("hoc ve", "tim hieu ve", "learn about")),
    ("pending", ("cho duyet", "danh sach cho duyet", "pending")),
    ("approve", ("duyet", "approve")),
    ("read", ("doc chu", "doc giup", "doc cai nay", "read this", "read text")),
    ("see", ("mo ta", "nhin xem", "em thay gi", "thay gi", "what do you see", "look")),
    ("snapshot", ("tao snapshot", "luu snapshot", "snapshot")),
    ("bye", ("tam biet", "goodbye", "bye")),
    ("stop", ("dung lai", "im lang", "stop")),
    ("eyes_off", ("tat mat", "nham mat", "dong mat", "tat camera", "eyes off")),
    ("eyes_on", ("mo mat", "bat mat", "bat camera", "mo camera", "eyes on")),
    ("app_open", ("mo ung dung", "mo app", "khoi dong ung dung", "open app")),
    ("app_quit", ("dong ung dung", "tat ung dung", "thoat ung dung", "dong app", "quit app", "close app")),
    ("shortcut", ("chay phim tat", "chay shortcut", "run shortcut")),
    ("web_search", ("tim tren mang", "tim tren google", "tra google", "tim kiem", "search for")),
    ("mute", ("tat tieng", "tat am thanh", "mute")),
    ("volume_up", ("tang am luong", "to len", "lon tieng len", "volume up")),
    ("volume_down", ("giam am luong", "nho tieng lai", "bot tieng", "volume down")),
    ("screenshot", ("chup man hinh", "take a screenshot")),
    # máy tính (beba/may.py): đặt trước iot_on / iot_off vì "bật", "tắt" chung chung
    ("pc_wifi_on", ("bat wifi", "mo wifi", "bat wi fi", "mo wi fi", "bat wai phai", "mo wai phai")),
    ("pc_wifi_off", ("tat wifi", "tat wi fi", "ngat wifi", "tat wai phai")),
    ("pc_bluetooth_on", ("bat bluetooth", "mo bluetooth", "bat blu tut", "mo blu tut")),
    ("pc_bluetooth_off", ("tat bluetooth", "tat blu tut")),
    ("pc_dark_on", ("bat che do toi", "bat giao dien toi", "bat dark mode", "chuyen sang giao dien toi")),
    ("pc_dark_off", ("tat che do toi", "bat giao dien sang", "tat dark mode", "chuyen sang giao dien sang")),
    ("pc_brightness_up", ("tang do sang", "sang man hinh len", "man hinh sang len")),
    ("pc_brightness_down", ("giam do sang", "toi man hinh lai", "man hinh toi lai")),
    ("pc_unmute", ("bat tieng", "mo tieng", "bat am thanh", "unmute")),
    ("pc_lock", ("khoa man hinh", "khoa may tinh", "lock screen")),
    ("pc_display_off", ("tat man hinh",)),
    ("pc_sleep", ("cho may ngu", "cho may tinh ngu", "may tinh di ngu")),
    ("pc_restart", ("khoi dong lai may", "restart may")),
    ("pc_shutdown", ("tat may tinh", "shutdown may", "shut down")),
    ("pc_logout", ("dang xuat may", "dang xuat khoi may", "log out")),
    ("iot_on", ("bat", "mo", "turn on", "open")),
    ("iot_off", ("tat", "dong", "turn off", "close")),
]

_PUNCT = " ,.!?:;"


def find_wake(text: str) -> tuple[bool, str]:
    """Trả về (có gọi tên không, phần câu còn lại sau tên)."""
    t = nfc(text)
    f = fold(t)
    for w in WAKE:
        i = f.find(w)
        if i >= 0:
            return True, t[i + len(w):].strip(_PUNCT)
    return False, t


def parse_command(text: str) -> tuple[str | None, str]:
    t = nfc(text).strip(_PUNCT)
    f = fold(t).replace("-", " ")  # Whisper viết "Wi-Fi"; cùng độ dài nên cắt arg vẫn đúng chỗ
    for cmd, keys in COMMANDS:
        for k in keys:
            if f.startswith(k) and (len(f) == len(k) or not f[len(k)].isalnum()):
                arg = t[len(k):].strip(_PUNCT)
                if cmd.startswith("iot") and (pc := _near_pc(f)):
                    return pc, ""
                return (cmd, f"{k}|{arg}") if cmd.startswith("iot") else (cmd, arg)
    return (pc, "") if (pc := _near_pc(f)) else (None, t)


def _near_pc(f: str, cutoff: float = 0.85) -> str | None:
    """Lệnh máy tính nghe lệch vài chữ ("bật chế nổ tối", "cho mái ngủ"). Ngưỡng 0.85 để "tắt máy lạnh" (0.83)
    không bị hiểu thành "tắt máy tính"."""
    best = max(((difflib.SequenceMatcher(None, f[:len(k)], k).ratio(), cmd)
                for cmd, keys in COMMANDS if cmd.startswith("pc_") for k in keys if len(k) >= 8), default=(0, None))
    return best[1] if best[0] >= cutoff else None
