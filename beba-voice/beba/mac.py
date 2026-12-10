"""Điều khiển máy Mac theo lời anh: mở / đóng ứng dụng, âm lượng, tìm trên mạng, chụp màn hình, chạy Phím tắt (Shortcuts).

Không chạy lệnh shell tuỳ ý bằng giọng nói. Việc phức tạp anh tạo thành Shortcut rồi bảo Bé Ba "chạy phím tắt <tên>".
"""
import difflib
import subprocess
import time
import urllib.parse
from pathlib import Path

from .text import fold

APP_DIRS = ("/Applications", "/Applications/Utilities", "/System/Applications",
            "/System/Applications/Utilities", str(Path.home() / "Applications"))
# Cách anh hay gọi -> tên ứng dụng thật
ALIASES = {"trinh duyet": "Safari", "chrome": "Google Chrome", "word": "Microsoft Word", "excel": "Microsoft Excel",
           "powerpoint": "Microsoft PowerPoint", "outlook": "Microsoft Outlook", "ghi chu": "Notes",
           "lich": "Calendar", "nhac": "Music", "anh": "Photos", "tin nhan": "Messages", "thu": "Mail",
           "may tinh": "Calculator", "cai dat": "System Settings", "terminal": "Terminal", "ban do": "Maps",
           "nhac nho": "Reminders", "danh ba": "Contacts", "camera": "Photo Booth"}


def _norm(s: str) -> str:
    return " ".join(fold(s).lower().replace(".app", "").split())


def installed_apps() -> dict[str, Path]:
    apps = {}
    for d in APP_DIRS:
        for p in Path(d).glob("*.app"):
            apps.setdefault(_norm(p.stem), p)
    return apps


def match(name: str, choices: dict, cutoff: float = 0.8):
    """Tìm tên gần đúng; khớp chặt để "tắt đèn" không nhầm thành một ứng dụng."""
    n = _norm(name)
    if not n:
        return None
    n = _norm(ALIASES.get(n, n))
    if n in choices:
        return choices[n]
    words = [k for k in choices if n in k.split() or k in n.split()]
    if len(words) == 1:
        return choices[words[0]]
    best = difflib.get_close_matches(n, list(choices), n=1, cutoff=cutoff)
    return choices[best[0]] if best else None


def _run(*args, timeout=15) -> subprocess.CompletedProcess:
    return subprocess.run(list(args), capture_output=True, text=True, timeout=timeout)


def _osa(script: str) -> str:
    return _run("osascript", "-e", script).stdout.strip()


def find_app(name: str) -> Path | None:
    return match(name, installed_apps())


def open_app(name: str) -> str | None:
    app = find_app(name)
    if not app:
        return None
    _run("open", "-a", str(app))
    return f"em đã mở {app.stem}"


def quit_app(name: str) -> str | None:
    app = find_app(name)
    if not app:
        return None
    _osa(f'tell application "{app.stem}" to quit')  # thoát êm, ứng dụng tự hỏi lưu nếu cần
    return f"em đã đóng {app.stem}"


def volume(delta: int | None = None, mute: bool = False) -> str:
    if mute:
        _osa("set volume with output muted")
        return "em đã tắt tiếng"
    cur = int(_osa("output volume of (get volume settings)") or 50)
    new = max(0, min(100, cur + (delta or 0)))
    _osa(f"set volume output volume {new} without output muted")
    return f"âm lượng giờ là {new} phần trăm"


def web_search(query: str) -> str:
    _run("open", "https://www.google.com/search?q=" + urllib.parse.quote(query))
    return f"em đã mở trang tìm kiếm {query}"


def screenshot() -> str:
    out = Path.home() / "Desktop" / time.strftime("BeBa chup man hinh %Y-%m-%d %H.%M.%S.png")
    _run("screencapture", "-x", str(out))
    return "em đã chụp màn hình, lưu ở Desktop"


def shortcuts() -> dict[str, str]:
    names = _run("shortcuts", "list").stdout.splitlines()
    return {_norm(n): n for n in names if n.strip()}


def run_shortcut(name: str) -> str:
    real = match(name, shortcuts(), cutoff=0.7)
    if not real:
        return f"em không tìm thấy phím tắt {name}, anh tạo trong ứng dụng Phím tắt giúp em nha"
    r = _run("shortcuts", "run", real, timeout=120)
    return f"em đã chạy phím tắt {real}" if r.returncode == 0 else f"phím tắt {real} báo lỗi"


class Pointer:
    """Thực hiện hành động của HandControl bằng chuột / phím thật (Quartz).

    Cần quyền Trợ năng: Cài đặt hệ thống > Quyền riêng tư & Bảo mật > Trợ năng, bật cho Terminal.
    """

    def __init__(self):
        import Quartz as Q
        self.Q = Q
        b = Q.CGDisplayBounds(Q.CGMainDisplayID())
        self.w, self.h = b.size.width, b.size.height
        self.pos, self.down = (self.w / 2, self.h / 2), False
        self.allowed = bool(Q.CGPreflightPostEventAccess())
        if not self.allowed:
            Q.CGRequestPostEventAccess()  # macOS hiện hộp thoại xin quyền Trợ năng
            print("[tay] Chưa có quyền Trợ năng: Cài đặt hệ thống > Quyền riêng tư & Bảo mật > Trợ năng, bật Terminal.")

    def _mouse(self, kind, button=None):
        Q = self.Q
        e = Q.CGEventCreateMouseEvent(None, kind, self.pos, Q.kCGMouseButtonLeft if button is None else button)
        Q.CGEventPost(Q.kCGHIDEventTap, e)

    def _key(self, code: int, flags):
        Q = self.Q
        for down in (True, False):
            e = Q.CGEventCreateKeyboardEvent(None, code, down)
            Q.CGEventSetFlags(e, flags)
            Q.CGEventPost(Q.kCGHIDEventTap, e)

    def do(self, action: tuple) -> str | None:
        Q, kind = self.Q, action[0]
        if kind == "move":
            self.pos = (action[1] * self.w, action[2] * self.h)
            self._mouse(Q.kCGEventLeftMouseDragged if self.down else Q.kCGEventMouseMoved)
        elif kind == "click":
            self._mouse(Q.kCGEventLeftMouseDown)
            self._mouse(Q.kCGEventLeftMouseUp)
            return "bấm chuột"
        elif kind == "down":
            self.down = True
            self._mouse(Q.kCGEventLeftMouseDown)
            return "giữ chuột (kéo)"
        elif kind == "up":
            self.down = False
            self._mouse(Q.kCGEventLeftMouseUp)
            return "thả chuột"
        elif kind == "zoom":  # Command + / Command -: phóng to, thu nhỏ (trình duyệt, Preview, Finder...)
            self._key(24 if action[1] == "in" else 27, Q.kCGEventFlagMaskCommand)
            return "phóng to" if action[1] == "in" else "thu nhỏ"
        elif kind == "space":  # Control + mũi tên: chuyển desktop
            self._key(124 if action[1] == "right" else 123, Q.kCGEventFlagMaskControl)
            return f"chuyển desktop sang {'phải' if action[1] == 'right' else 'trái'}"
        return None
