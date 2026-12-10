"""Gác cổng chạy nền: cảnh báo đăng nhập trái phép và người lạ trước camera máy.

- LoginWatch đọc nhật ký hệ thống (Linux: journalctl, Mac: log stream), đẩy ("dangnhap", dịch vụ, thông tin) vào bus.
- Gate quyết định làm gì: nói cảnh báo, chụp ảnh lưu vào vault/security, báo lên màn hình, khoá màn hình khi cần.
Chỉ khoá MÀN HÌNH máy tính (lệnh "lock" có sẵn trong may.py), không bao giờ đụng khoá cửa, báo động.
"""
import json
import re
import shutil
import subprocess
import sys
import threading
import time

from . import config

# Mỗi mẫu: (regex, kiểu, nơi). Nhóm có tên: user, ip, service.
_PATTERNS = [
    (r"Failed (?:password|publickey|keyboard-interactive/pam) for (?:invalid user )?(?P<user>\S+) from (?P<ip>[\d.:a-fA-F]+)",
     "fail", "remote"),
    (r"Invalid user (?P<user>\S+) from (?P<ip>[\d.:a-fA-F]+)", "fail", "remote"),
    (r"Accepted (?:password|publickey|keyboard-interactive/pam) for (?P<user>\S+) from (?P<ip>[\d.:a-fA-F]+)", "ok", "remote"),
    (r"pam_unix\((?P<service>[\w.-]+):auth\): authentication failure(?:.*?\buser=(?P<user>\S+))?", "fail", "local"),
    (r"(?P<user>\S+) : (?:\d+ )?incorrect password attempts?", "fail", "local"),
    (r"FAILED to authenticate to gain authorization", "fail", "local"),
    (r"[Aa]uthentication failed for (?:user )?(?P<user>\S+)", "fail", "local"),
]
_SERVICE = {"sshd": "SSH", "sudo": "sudo", "su": "su", "login": "đăng nhập", "greetd": "màn hình đăng nhập",
            "swaylock": "màn hình khoá", "polkit-1": "quyền quản trị", "polkitd": "quyền quản trị",
            "loginwindow": "màn hình đăng nhập", "screensaverengine": "màn hình khoá"}


def parse_auth(text: str, ident: str = "") -> dict | None:
    """Một dòng nhật ký -> {"kind": fail|ok, "where": local|remote, "service", "user", "ip"} hoặc None."""
    for pat, kind, where in _PATTERNS:
        m = re.search(pat, text)
        if m:
            g = {k: v for k, v in m.groupdict().items() if v}
            service = g.get("service") or ("sshd" if where == "remote" else ident)
            if "incorrect password" in text:
                service = "sudo"
            return {"kind": kind, "where": where, "service": service, "user": g.get("user", ""), "ip": g.get("ip", "")}
    return None


def describe(info: dict) -> str:
    svc = _SERVICE.get(info.get("service", ""), info.get("service") or "hệ thống")
    who = f" vào tài khoản {info['user']}" if info.get("user") else ""
    if info["where"] == "remote":
        verb = "đăng nhập thành công" if info["kind"] == "ok" else "thử đăng nhập sai"
        return f"máy {info.get('ip') or 'lạ'} {verb} qua {svc}{who}"
    return f"có người nhập sai mật khẩu ở {svc}{who}"


class LoginWatch:
    """Đọc nhật ký hệ thống liên tục. Linux cần user thuộc nhóm systemd-journal (BebaOS đã thêm sẵn)."""

    MAC_PREDICATE = ('(process == "sshd" AND (eventMessage CONTAINS "Failed" OR eventMessage CONTAINS "Invalid user" '
                     'OR eventMessage CONTAINS "Accepted")) OR (process == "sudo" AND eventMessage CONTAINS "incorrect password") '
                     'OR eventMessage CONTAINS[c] "authentication failed"')

    def __init__(self, bus):
        self.bus, self.error = bus, ""

    @staticmethod
    def command() -> list[str] | None:
        if sys.platform.startswith("linux") and shutil.which("journalctl"):
            cmd = ["journalctl", "-f", "-n", "0", "-o", "json"]
            for comm in ("sshd", "sudo", "su", "login", "greetd", "swaylock", "polkitd", "unix_chkpwd"):
                cmd += [f"_COMM={comm}", "+"]
            return cmd[:-1]
        if sys.platform == "darwin" and shutil.which("log"):
            return ["log", "stream", "--style", "ndjson", "--predicate", LoginWatch.MAC_PREDICATE]
        return None

    def start(self) -> str:
        cmd = self.command()
        if not cmd:
            self.error = "máy này không đọc được nhật ký đăng nhập"
            return self.error
        threading.Thread(target=self._run, args=(cmd,), daemon=True).start()
        return "đang theo dõi đăng nhập"

    def _run(self, cmd):
        while True:
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
                for line in proc.stdout:
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    text = rec.get("MESSAGE") or rec.get("eventMessage") or ""
                    ident = rec.get("SYSLOG_IDENTIFIER") or rec.get("_COMM") or \
                        (rec.get("processImagePath") or "").rsplit("/", 1)[-1].lower()
                    if isinstance(text, str) and (info := parse_auth(text, ident)):
                        self.bus.put(("dangnhap", info["service"], info))
                self.error = "nhật ký đăng nhập bị ngắt, đang mở lại"
            except OSError as e:
                self.error = f"không đọc được nhật ký: {e}"
            time.sleep(10)


def notify(title: str, body: str):
    """Thông báo lên màn hình (Linux: notify-send, Mac: Trung tâm thông báo)."""
    try:
        if shutil.which("notify-send"):
            subprocess.run(["notify-send", "-u", "critical", "-a", "Bé Ba", title, body], timeout=5)
        elif sys.platform == "darwin":
            def esc(s):
                return s.replace("\\", "\\\\").replace('"', '\\"')
            subprocess.run(["osascript", "-e", f'display notification "{esc(body)}" with title "{esc(title)}"'], timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


class Gate:
    """Quyết định khi có người lạ / đăng nhập sai. Trả về danh sách việc để vòng chính làm:
    ("say", câu), ("notify", câu), ("photo", ghi chú: lưu kèm ảnh camera máy), ("log", ghi chú), ("lock", lý do).
    Tách khỏi phần cứng để test được."""

    def __init__(self, away: float | None = None, fails_lock: int | None = None, window: float = 600,
                 lock: bool | None = None):
        self.away = config.GATE_AWAY_SECONDS if away is None else away
        self.fails_lock = config.GATE_FAILS_LOCK if fails_lock is None else fails_lock
        self.lock = config.GATE_LOCK if lock is None else lock
        self.window = window
        self.known_at = time.time()  # lần cuối thấy người quen; lúc mới chạy coi như anh đang ngồi đó
        self.fails: list[float] = []
        self.strangers: list[float] = []  # các lần camera máy thấy người chưa quen
        self._last: dict = {}  # chống nói lặp: khoá -> thời điểm

    def _once(self, key, every: float, now: float) -> bool:
        if now - self._last.get(key, -1e9) < every:
            return False
        self._last[key] = now
        return True

    def owner_near(self, now: float) -> bool:
        return now - self.known_at < self.away

    def seen_known(self, now: float | None = None):
        self.known_at = time.time() if now is None else now
        self.strangers.clear()

    def stranger(self, now: float | None = None) -> list:
        now = time.time() if now is None else now
        # camera báo người lạ mỗi phút 1 lần; phải thấy 2 lần liền (không xen người quen) mới tính, tránh nhận nhầm chủ máy
        self.strangers = [t for t in self.strangers if now - t < 150] + [now]
        if self.owner_near(now) or len(self.strangers) < 2 or not self._once("stranger", 300, now):
            return []
        acts = [("photo", "Người lạ trước máy khi không có người quen"),
                ("say", "Cảnh báo: có người lạ đang ngồi trước máy, em đã chụp ảnh lại."),
                ("notify", "Người lạ trước máy, em đã chụp ảnh.")]
        if self.lock:
            acts.append(("lock", "người lạ trước máy"))
        return acts

    def login(self, info: dict, now: float | None = None) -> list:
        now = time.time() if now is None else now
        text = describe(info)
        if info["where"] == "remote":
            if info["kind"] == "ok":  # đăng nhập từ xa thành công: luôn báo
                return [("log", _cap(text)), ("say", f"Thưa anh, {text}."), ("notify", _cap(text))]
            if not self._once(("remote", info.get("ip")), 300, now):  # dò mật khẩu: báo mỗi IP 5 phút 1 lần
                return [("log", _cap(text))]
            return [("log", _cap(text)), ("say", f"Cảnh báo: {text}."), ("notify", _cap(text))]
        # tại máy: pam_unix và sudo cùng báo 1 lần gõ sai, gộp lại trong 3 giây
        if not self._once(("local", info.get("service"), info.get("user")), 3, now):
            return []
        self.fails = [t for t in self.fails if now - t < self.window] + [now]
        n = len(self.fails)
        acts = [("photo", f"{_cap(text)} (lần {n} trong {int(self.window / 60)} phút)")]
        if n >= self.fails_lock and not self.owner_near(now):
            acts += [("say", f"Cảnh báo: {n} lần nhập sai mật khẩu mà em không thấy anh, em khoá máy và đã chụp ảnh."),
                     ("notify", f"{n} lần nhập sai mật khẩu, đã khoá máy và chụp ảnh.")]
            if self.lock:
                acts.append(("lock", "nhập sai mật khẩu nhiều lần"))
        elif n >= 2:
            acts += [("say", f"Thưa anh, {text}, lần thứ {n}."), ("notify", f"{_cap(text)} (lần {n}).")]
        else:
            acts.append(("notify", _cap(text)))
        return acts
