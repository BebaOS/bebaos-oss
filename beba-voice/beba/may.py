"""Bật / tắt mọi thứ trên máy tính theo lời anh, chạy được trên Mac, Ubuntu (Linux) và Windows.

Chỉ chạy các lệnh viết sẵn trong ACTIONS (danh sách argv, không qua shell), không chạy lệnh tuỳ ý bằng giọng nói.
Không có khoá cửa, báo động: những thứ đó không bao giờ điều khiển bằng giọng nói.
Tắt máy, khởi động lại, đăng xuất phải hỏi lại anh trước (CONFIRM).
"""
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

from .text import fold

OS = "mac" if sys.platform == "darwin" else "win" if sys.platform.startswith("win") else "linux"

_PS = ["powershell", "-NoProfile", "-Command"]
_SE = 'tell application "System Events" to '
_WIN_BRIGHT = ("$b=(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness;"
               "(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,[math]::{f}(100*{c},$b{d}))")
_WIN_KEY = "$w=New-Object -ComObject WScript.Shell; 1..{n} | % {{ $w.SendKeys([char]{k}) }}"
_THEME = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"

# tên -> (Bé Ba nói gì khi xong, các lệnh theo hệ điều hành). "{wifi}" = tên card Wi-Fi của Mac, tìm lúc chạy.
ACTIONS = {
    "wifi_on": ("em đã bật Wi-Fi", {
        "mac": [["networksetup", "-setairportpower", "{wifi}", "on"]],
        "linux": [["nmcli", "radio", "wifi", "on"]],
        "win": [["netsh", "interface", "set", "interface", "name=Wi-Fi", "admin=enabled"]]}),
    "wifi_off": ("em đã tắt Wi-Fi", {
        "mac": [["networksetup", "-setairportpower", "{wifi}", "off"]],
        "linux": [["nmcli", "radio", "wifi", "off"]],
        "win": [["netsh", "interface", "set", "interface", "name=Wi-Fi", "admin=disabled"]]}),
    "bluetooth_on": ("em đã bật Bluetooth", {
        "mac": [["blueutil", "--power", "1"]], "linux": [["rfkill", "unblock", "bluetooth"]]}),
    "bluetooth_off": ("em đã tắt Bluetooth", {
        "mac": [["blueutil", "--power", "0"]], "linux": [["rfkill", "block", "bluetooth"]]}),
    "dark_on": ("em đã bật giao diện tối", {
        "mac": [["osascript", "-e", _SE + "tell appearance preferences to set dark mode to true"]],
        "linux": [["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", "prefer-dark"]],
        "win": [["reg", "add", _THEME, "/v", k, "/t", "REG_DWORD", "/d", "0", "/f"]
                for k in ("AppsUseLightTheme", "SystemUsesLightTheme")]}),
    "dark_off": ("em đã chuyển sang giao diện sáng", {
        "mac": [["osascript", "-e", _SE + "tell appearance preferences to set dark mode to false"]],
        "linux": [["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", "default"]],
        "win": [["reg", "add", _THEME, "/v", k, "/t", "REG_DWORD", "/d", "1", "/f"]
                for k in ("AppsUseLightTheme", "SystemUsesLightTheme")]}),
    "brightness_up": ("em đã tăng độ sáng màn hình", {
        "mac": [["osascript", "-e", _SE + "key code 144"]] * 2,
        "linux": [["brightnessctl", "set", "10%+"]],
        "win": [[*_PS, _WIN_BRIGHT.format(f="Min", c=1, d="+10")]]}),
    "brightness_down": ("em đã giảm độ sáng màn hình", {
        "mac": [["osascript", "-e", _SE + "key code 145"]] * 2,
        "linux": [["brightnessctl", "set", "10%-"]],
        "win": [[*_PS, _WIN_BRIGHT.format(f="Max", c=0, d="-10")]]}),
    "unmute": ("em đã bật tiếng lại", {
        "mac": [["osascript", "-e", "set volume without output muted"]],
        "linux": [["pactl", "set-sink-mute", "@DEFAULT_SINK@", "0"]],
        "win": [[*_PS, _WIN_KEY.format(n=1, k=173)]]}),  # Windows chỉ có phím bật / tắt tiếng
    "lock": ("em đã khoá màn hình", {
        "mac": [["osascript", "-e", _SE + 'keystroke "q" using {control down, command down}']],
        "linux": [["loginctl", "lock-session"]],
        "win": [["rundll32.exe", "user32.dll,LockWorkStation"]]}),
    "display_off": ("em đã tắt màn hình", {
        "mac": [["pmset", "displaysleepnow"]], "linux": [["xset", "dpms", "force", "off"]]}),
    "sleep": ("em cho máy ngủ đây", {
        "mac": [["pmset", "sleepnow"]], "linux": [["systemctl", "suspend"]],
        "win": [["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"]]}),
    "restart": ("em khởi động lại máy đây", {
        "mac": [["osascript", "-e", _SE + "restart"]], "linux": [["systemctl", "reboot"]],
        "win": [["shutdown", "/r", "/t", "0"]]}),
    "shutdown": ("em tắt máy đây", {
        "mac": [["osascript", "-e", _SE + "shut down"]], "linux": [["systemctl", "poweroff"]],
        "win": [["shutdown", "/s", "/t", "0"]]}),
    "logout": ("em đăng xuất đây", {
        "mac": [["osascript", "-e", _SE + "log out"]], "linux": [["loginctl", "terminate-user", "{user}"]],
        "win": [["shutdown", "/l"]]}),
}
CONFIRM = {"restart": "khởi động lại máy", "shutdown": "tắt máy tính", "logout": "đăng xuất khỏi máy"}
# cách nói -> hành động, cho não chọn khi anh nói tự do (danh sách đóng, não chỉ được chọn trong đây)
SAYS = {"wifi_on": "bật wifi", "wifi_off": "tắt wifi", "bluetooth_on": "bật bluetooth", "bluetooth_off": "tắt bluetooth",
        "dark_on": "bật giao diện tối", "dark_off": "bật giao diện sáng", "brightness_up": "tăng độ sáng màn hình",
        "brightness_down": "giảm độ sáng màn hình", "unmute": "bật tiếng", "mute": "tắt tiếng",
        "volume_up": "tăng âm lượng", "volume_down": "giảm âm lượng", "lock": "khoá màn hình máy tính",
        "display_off": "tắt màn hình", "sleep": "cho máy ngủ", "restart": "khởi động lại máy",
        "shutdown": "tắt máy tính", "logout": "đăng xuất", "screenshot": "chụp màn hình"}
HINT = {"blueutil": "brew install blueutil", "brightnessctl": "sudo apt install brightnessctl", "nmcli": "sudo apt install network-manager"}


def _wifi_dev() -> str:
    out = subprocess.run(["networksetup", "-listallhardwareports"], capture_output=True, text=True).stdout
    m = re.search(r"Hardware Port: (?:Wi-Fi|AirPort)\nDevice: (\w+)", out)
    return m.group(1) if m else "en0"


def commands(action: str, os_name: str = OS) -> list[list[str]] | None:
    """Các lệnh của một hành động trên hệ điều hành này (None = máy này chưa làm được)."""
    return ACTIONS.get(action, ("", {}))[1].get(os_name)


def run(action: str, os_name: str = OS) -> str:
    cmds = commands(action, os_name)
    if not cmds:
        return "việc này em chưa làm được trên máy này ạ"
    if not shutil.which(cmds[0][0]):
        hint = HINT.get(cmds[0][0])
        return f"máy chưa có {cmds[0][0]}" + (f", anh cài bằng lệnh {hint} giúp em nha" if hint else " ạ")
    fill = {"{wifi}": _wifi_dev() if any("{wifi}" in c for c in cmds) else "", "{user}": Path.home().name}
    for c in cmds:
        r = subprocess.run([fill.get(a, a) for a in c], capture_output=True, text=True, timeout=20)
        if r.returncode != 0:
            return f"em làm chưa được, máy báo: {(r.stderr or r.stdout).strip()[:120] or 'lỗi'}"
        time.sleep(0.05)
    return ACTIONS[action][0]


# ---------- mở / đóng ứng dụng, âm lượng, chụp màn hình, tìm web: Mac dùng mac.py, máy khác dùng lệnh của nó ----------
def open_app(name: str) -> str | None:
    if OS == "mac":
        from . import mac
        return mac.open_app(name)
    exe = shutil.which(name) or shutil.which(name.lower().replace(" ", "-"))
    if OS == "linux":
        if exe:
            subprocess.Popen([exe], start_new_session=True)
        elif subprocess.run(["gtk-launch", name.lower().replace(" ", "-")], capture_output=True).returncode != 0:
            return None
    else:
        subprocess.Popen(["cmd", "/c", "start", "", exe or name])
    return f"em đã mở {name}"


def quit_app(name: str) -> str | None:
    if OS == "mac":
        from . import mac
        return mac.quit_app(name)
    # tên đúng của tiến trình, không đóng theo một mảnh tên cho khỏi đóng nhầm
    r = subprocess.run(["pkill", "-x", "-i", name] if OS == "linux" else ["taskkill", "/IM", f"{name}.exe"],
                       capture_output=True)
    return f"em đã đóng {name}" if r.returncode == 0 else None


def volume(delta: int | None = None, mute: bool = False) -> str:
    if OS == "mac":
        from . import mac
        return mac.volume(delta, mute)
    if OS == "linux":
        args = ["set-sink-mute", "@DEFAULT_SINK@", "1"] if mute else ["set-sink-volume", "@DEFAULT_SINK@", f"{delta:+d}%"]
        subprocess.run(["pactl", *args], capture_output=True)
    else:
        n, k = (1, 173) if mute else (max(1, abs(delta or 0) // 2), 175 if (delta or 0) > 0 else 174)
        subprocess.run([*_PS, _WIN_KEY.format(n=n, k=k)], capture_output=True)
    return "em đã tắt tiếng" if mute else ("em đã tăng âm lượng" if (delta or 0) > 0 else "em đã giảm âm lượng")


def web_search(query: str) -> str:
    if OS == "mac":
        from . import mac
        return mac.web_search(query)
    url = "https://www.google.com/search?q=" + urllib.parse.quote(query)
    subprocess.Popen(["xdg-open", url] if OS == "linux" else ["cmd", "/c", "start", "", url])
    return f"em đã mở trang tìm kiếm {query}"


def screenshot() -> str:
    if OS == "mac":
        from . import mac
        return mac.screenshot()
    if OS == "linux" and (tool := shutil.which("gnome-screenshot") or shutil.which("grim")):
        out = Path.home() / "Desktop" / time.strftime("BeBa chup man hinh %Y-%m-%d %H.%M.%S.png")
        out.parent.mkdir(exist_ok=True)
        subprocess.run([tool, "-f", str(out)] if tool.endswith("gnome-screenshot") else [tool, str(out)])
        return "em đã chụp màn hình, lưu ở Desktop"
    return "việc này em chưa làm được trên máy này ạ"


# ---------- não chọn hành động khi anh nói tự do ----------
_CUE = ("wifi", "wi fi", "bluetooth", "do sang", "man hinh", "giao dien", "che do toi", "dark", "am luong", "tieng",
        "khoa may", "ngu", "khoi dong lai", "tat may", "dang xuat", "restart", "shutdown", "chup man")
_VERB = ("bat", "tat", "mo", "tang", "giam", "khoa", "ngat", "chuyen", "doi", "bot", "them", "cho may", "turn")
_NEVER = ("cua", "bao dong", "camera", "khoa cua")  # khoá cửa, báo động: không bao giờ, kể cả khi não chọn nhầm


def guess(text: str, brain) -> str | None:
    """Câu nói tự do ("anh muốn màn hình tối bớt") -> tên hành động trong SAYS, hoặc None. Chỉ hỏi não khi có từ gợi ý."""
    f = fold(text)
    has = lambda words: any(re.search(rf"\b{w}\b", f) for w in words)
    # cần cả từ gợi ý lẫn động từ điều khiển, để "tiếng Anh là gì" không bị hiểu thành bật tiếng
    if not has(_CUE) or not has(_VERB) or has(_NEVER):
        return None
    menu = "\n".join(f"- {k}: {v}" for k, v in SAYS.items())
    try:
        out = brain.json(f"Anh nói: \"{text}\"\nChọn đúng MỘT việc trên máy tính anh muốn làm, trong danh sách:\n{menu}\n"
                         'Không khớp việc nào thì chọn "none". Trả về JSON {"action": "<tên>"}.')
    except Exception:
        return None
    a = str((out or {}).get("action", "")).strip()
    return a if a in SAYS else None


# ---------- đọc màn hình, tình trạng máy ----------
def ocr_image(data: bytes) -> str:
    """Đọc chữ trong ảnh trên Linux bằng tesseract (tiếng Việt + tiếng Anh)."""
    if not shutil.which("tesseract"):
        return ""
    r = subprocess.run(["tesseract", "stdin", "stdout", "-l", "vie+eng"], input=data, capture_output=True)
    return " ".join(r.stdout.decode("utf-8", "replace").split())


def read_screen() -> str | None:
    """Chữ đang hiện trên màn hình (Mac: Apple Vision; Linux Wayland: grim + tesseract). None nếu chưa làm được."""
    if OS == "linux" and shutil.which("grim"):
        shot = subprocess.run(["grim", "-"], capture_output=True).stdout
        return ocr_image(shot) if shot else None
    if OS != "mac":
        return None
    import tempfile
    from ocrmac import ocrmac
    from PIL import Image
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        subprocess.run(["screencapture", "-x", f.name], check=True)
        lines = ocrmac.OCR(Image.open(f.name), language_preference=["vi-VT", "en-US"]).recognize()
    return " ".join(t for t, conf, _ in lines if conf > 0.4)


def status() -> str:
    """Pin, CPU, RAM, mạng: nói gọn một câu."""
    import socket
    import psutil
    parts = []
    if (b := psutil.sensors_battery()) is not None:
        parts.append(f"pin {b.percent:.0f} phần trăm" + (", đang sạc" if b.power_plugged else ""))
    vm = psutil.virtual_memory()
    parts.append(f"CPU {psutil.cpu_percent(0.3):.0f} phần trăm")
    parts.append(f"RAM dùng {(vm.total - vm.available) / 2**30:.1f} trên {vm.total / 2**30:.0f} GB".replace(".", ","))
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=2).close()
        parts.append("có mạng")
    except OSError:
        parts.append("đang mất mạng")
    return "máy đang " + ", ".join(parts)
