"""Bảng nổi nhỏ trong suốt trên desktop + biểu tượng "BB" trên thanh menu (giao diện gốc macOS, không dùng trình duyệt).

Chạy thành tiến trình riêng do Bé Ba bật lên, đọc trạng thái và gửi lệnh qua cổng nội bộ 127.0.0.1.
"""
import json
import os
import urllib.parse
import urllib.request

import AppKit as A
import objc
from Foundation import NSObject, NSTimer

PORT = os.environ.get("BEBA_PANEL_PORT", "8765")
TOKEN = os.environ.get("BEBA_PANEL_TOKEN", "")
URL = f"http://127.0.0.1:{PORT}"
W, H = 380, 410
CW, CH = 360, 250  # khung xem camera


def fetch_state() -> dict:
    with urllib.request.urlopen(URL + "/state", timeout=1) as r:
        return json.loads(r.read())


def fetch_bytes(path: str) -> bytes | None:
    try:
        with urllib.request.urlopen(URL + path, timeout=1) as r:
            return r.read()
    except Exception:
        return None


def send(action: str, text: str = ""):
    req = urllib.request.Request(URL + "/cmd", json.dumps({"action": action, "text": text}).encode(),
                                 {"X-BeBa": TOKEN, "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=2).close()
    except Exception:
        pass


def status_color(status: str):
    rgb = {"nghe": (0.22, 0.84, 1), "nghĩ": (1, 0.72, 0.3), "nói": (0.3, 1, 0.65)}
    for key, c in rgb.items():
        if key in status:
            return A.NSColor.colorWithSRGBRed_green_blue_alpha_(*c, 1)
    return A.NSColor.grayColor()


class FloatPanel(A.NSPanel):
    def canBecomeKeyWindow(self):  # cho phép gõ vào ô câu hỏi
        return True


def label(frame, size=12, color=None, bold=False):
    f = A.NSTextField.labelWithString_("")
    f.setFrame_(frame)
    f.setFont_(A.NSFont.boldSystemFontOfSize_(size) if bold else A.NSFont.systemFontOfSize_(size))
    f.setTextColor_(color or A.NSColor.whiteColor())
    f.setLineBreakMode_(A.NSLineBreakByTruncatingTail)
    return f


def float_window(rect, w_, h_):
    """Cửa sổ nổi trong suốt, bo góc, kéo đi được, hiện ở mọi desktop."""
    style = A.NSWindowStyleMaskBorderless | A.NSWindowStyleMaskNonactivatingPanel
    w = FloatPanel.alloc().initWithContentRect_styleMask_backing_defer_(rect, style, A.NSBackingStoreBuffered, False)
    w.setLevel_(A.NSFloatingWindowLevel)
    w.setOpaque_(False)
    w.setBackgroundColor_(A.NSColor.clearColor())
    w.setAlphaValue_(0.93)
    w.setHasShadow_(True)
    w.setMovableByWindowBackground_(True)  # kéo bảng đi đâu cũng được
    w.setHidesOnDeactivate_(False)
    w.setAppearance_(A.NSAppearance.appearanceNamed_(A.NSAppearanceNameVibrantDark))  # luôn nền tối, chữ rõ dù phía sau sáng
    w.setBecomesKeyOnlyIfNeeded_(True)  # chỉ nhận phím khi anh bấm vào ô gõ, không giành chữ anh đang gõ ở chỗ khác
    w.setCollectionBehavior_(A.NSWindowCollectionBehaviorCanJoinAllSpaces
                             | A.NSWindowCollectionBehaviorFullScreenAuxiliary)
    bg = A.NSVisualEffectView.alloc().initWithFrame_(((0, 0), (w_, h_)))
    bg.setMaterial_(A.NSVisualEffectMaterialHUDWindow)
    bg.setBlendingMode_(A.NSVisualEffectBlendingModeBehindWindow)
    bg.setState_(A.NSVisualEffectStateActive)
    bg.setWantsLayer_(True)
    bg.layer().setCornerRadius_(14)
    bg.layer().setMasksToBounds_(True)
    w.setContentView_(bg)
    return w, bg



class Controller(NSObject):
    def init(self):
        self = objc.super(Controller, self).init()
        self.fails, self.paused, self.eyes_off, self.armed = 0, False, False, 0
        self.build_window()
        self.build_cam_window()
        self.build_menu()
        self.timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            0.7, self, "tick:", None, True)
        self.cam_timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            0.4, self, "camTick:", None, True)
        self.cam_names, self.cam_ticks = [], 0
        return self

    def build_cam_window(self):
        f = self.window.frame()
        rect = ((f.origin.x + f.size.width - CW, f.origin.y - CH - 10), (CW, CH))
        self.cam_window, bg = float_window(rect, CW, CH)
        self.cam_pick = A.NSPopUpButton.alloc().initWithFrame_pullsDown_(((10, CH - 34), (CW - 20, 26)), False)
        self.cam_pick.setFont_(A.NSFont.systemFontOfSize_(12))
        self.cam_view = A.NSImageView.alloc().initWithFrame_(((8, 8), (CW - 16, CH - 48)))
        self.cam_view.setImageScaling_(A.NSImageScaleProportionallyUpOrDown)
        self.cam_note = label(((8, CH / 2 - 20), (CW - 16, 18)), 12, A.NSColor.colorWithWhite_alpha_(0.75, 1))
        self.cam_note.setAlignment_(A.NSTextAlignmentCenter)
        for v in (self.cam_pick, self.cam_view, self.cam_note):
            bg.addSubview_(v)

    def build_window(self):
        vis = A.NSScreen.mainScreen().visibleFrame()
        rect = ((vis.origin.x + vis.size.width - W - 16, vis.origin.y + vis.size.height - H - 16), (W, H))
        w, bg = float_window(rect, W, H)
        mute = A.NSColor.colorWithWhite_alpha_(0.75, 1)

        self.dot = label(((12, H - 30), (18, 20)), 16, bold=True)
        self.dot.setStringValue_("●")
        self.status = label(((30, H - 30), (W - 42, 20)), 13, bold=True)
        self.level = A.NSLevelIndicator.alloc().initWithFrame_(((12, H - 44), (W - 24, 8)))
        self.level.setLevelIndicatorStyle_(A.NSLevelIndicatorStyleContinuousCapacity)
        self.level.setMaxValue_(1.0)
        self.level.setWarningValue_(0.5)  # vạch giữa = ngưỡng nghe
        self.level.setCriticalValue_(2.0)
        self.info = label(((12, H - 64), (W - 24, 16)), 11, mute)
        # việc đang / vừa làm: nghe gì -> hiểu thành gì -> xong hay chưa được, mất bao lâu
        self.task = label(((12, H - 108), (W - 24, 40)), 11, bold=True)
        self.task.setMaximumNumberOfLines_(3)
        self.task.setLineBreakMode_(A.NSLineBreakByWordWrapping)
        # đang nghĩ gì: các bước nhỏ của việc đang làm (tra bộ nhớ, tìm mạng, não đang nghĩ, đang nói câu nào)
        self.steps = label(((12, H - 196), (W - 24, 84)), 10, A.NSColor.colorWithRed_green_blue_alpha_(0.55, 0.85, 1, 1))
        self.steps.setMaximumNumberOfLines_(6)
        # biểu đồ 60 giây gần nhất: CPU, GPU, RAM, ổ đĩa
        mono = A.NSFont.monospacedSystemFontOfSize_weight_(10.5, 0.0)
        self.sparks = {}
        for i, (key, rgb) in enumerate((("cpu", (0.4, 0.9, 1)), ("gpu", (0.75, 0.6, 1)), ("ram", (1, 0.8, 0.35)),
                                         ("disk_io", (0.5, 1, 0.6)))):
            f = label(((12, H - 218 - i * 17), (W - 24, 16)), 10, A.NSColor.colorWithRed_green_blue_alpha_(*rgb, 1))
            f.setFont_(mono)
            self.sparks[key] = f
        self.log = label(((12, 62), (W - 24, H - 352)), 11)
        self.log.setMaximumNumberOfLines_(3)
        self.log.setLineBreakMode_(A.NSLineBreakByWordWrapping)
        self.ask = A.NSTextField.alloc().initWithFrame_(((12, 34), (W - 24, 22)))
        self.ask.setPlaceholderString_("Gõ câu hỏi rồi Enter...")
        self.ask.setTarget_(self)
        self.ask.setAction_("ask:")
        bw = (W - 24 - 5 * 4) / 6
        self.buttons = {}
        for i, (key, title) in enumerate((("wake", "🎙 Gọi"), ("pause", "⏸ Dừng"), ("eyes", "👁 Mắt"),
                                          ("cam", "📷 Xem"), ("wrong", "👎 Sai"), ("quit", "⏻ Tắt"))):
            b = A.NSButton.buttonWithTitle_target_action_(title, self, key + ":")
            b.setFrame_(((12 + i * (bw + 4), 6), (bw, 24)))
            b.setFont_(A.NSFont.systemFontOfSize_(11))
            self.buttons[key] = b
        for v in (self.dot, self.status, self.level, self.info, self.task, self.steps, *self.sparks.values(),
                  self.log, self.ask, *self.buttons.values()):
            bg.addSubview_(v)
        w.orderFrontRegardless()
        self.window = w

    def build_menu(self):
        self.item = A.NSStatusBar.systemStatusBar().statusItemWithLength_(A.NSVariableStatusItemLength)
        self.item.button().setTitle_("BB")
        menu = A.NSMenu.alloc().init()
        for title, sel in (("Hiện / ẩn bảng Bé Ba", "toggle:"), ("Hiện / ẩn khung camera", "cam:"), ("Gọi Bé Ba", "wake:"),
                           ("Tạm dừng / nghe lại", "pause:"), ("Tắt / bật mắt", "eyes:"), (None, None),
                           ("Tắt Bé Ba", "quitNow:")):
            if title is None:
                menu.addItem_(A.NSMenuItem.separatorItem())
                continue
            it = A.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, sel, "")
            it.setTarget_(self)
            menu.addItem_(it)
        self.item.setMenu_(menu)

    # --- nút bấm ---
    def wake_(self, _):
        send("wake")

    def pause_(self, _):
        send("resume" if self.paused else "pause")

    def eyes_(self, _):
        send("eyes_on" if self.eyes_off else "eyes_off")

    def wrong_(self, _):  # việc vừa rồi Bé Ba làm sai: không nhớ câu trả lời đó, không đưa vào train
        send("wrong")

    def cam_(self, _):
        if self.cam_window.isVisible():
            self.cam_window.orderOut_(None)
        else:
            self.cam_ticks = 0  # lấy lại danh sách camera ngay
            self.cam_window.orderFrontRegardless()

    def camTick_(self, _):
        """Chỉ lấy hình khi khung camera đang mở, cho nhẹ máy."""
        if not self.cam_window.isVisible():
            return
        if self.cam_ticks % 10 == 0:  # khoảng 4 giây cập nhật danh sách camera (bật coi nhà thì có thêm camera)
            names = json.loads(fetch_bytes("/cams") or b"[]")
            if names != self.cam_names:
                keep = self.cam_pick.titleOfSelectedItem()
                self.cam_pick.removeAllItems()
                self.cam_pick.addItemsWithTitles_(names)
                if keep in names:
                    self.cam_pick.selectItemWithTitle_(keep)
                self.cam_names = names
        self.cam_ticks += 1
        name = self.cam_pick.titleOfSelectedItem() or "máy"
        data = fetch_bytes("/cam?n=" + urllib.parse.quote(name))
        if data:
            self.cam_view.setImage_(A.NSImage.alloc().initWithData_(A.NSData.dataWithBytes_length_(data, len(data))))
            self.cam_note.setStringValue_("")
        else:
            self.cam_view.setImage_(None)
            self.cam_note.setStringValue_("Mắt đang tắt hoặc camera chưa có hình" if self.cam_names
                                          else "Chưa có camera nào (nói \"Bé Ba, mở mắt\")")

    def quit_(self, _):  # bấm 2 lần trong 3 giây mới tắt, tránh bấm nhầm
        if self.armed:
            return self.quitNow_(None)
        self.armed = 4
        self.buttons["quit"].setTitle_("Chắc chưa?")

    def quitNow_(self, _):
        send("quit")
        self.status.setStringValue_("Đang lưu bàn giao rồi tắt...")

    def toggle_(self, _):
        if self.window.isVisible():
            self.window.orderOut_(None)
        else:
            self.window.orderFrontRegardless()

    def ask_(self, sender):
        text = sender.stringValue().strip()
        if text:
            send("ask", text)
            sender.setStringValue_("")

    def show_task(self, t: dict):
        self.steps.setStringValue_("\n".join("› " + b for b in t.get("buoc", [])) or "› đang chờ việc")
        self.task.setStringValue_(task_text(t))
        r, g, b = TASK_LOOK.get(t.get("trang_thai"), ("", (0.85, 0.85, 0.85)))[1]
        self.task.setTextColor_(A.NSColor.colorWithRed_green_blue_alpha_(r, g, b, 1))

    # --- cập nhật mỗi 0,7 giây ---
    def tick_(self, _):
        if self.armed:
            self.armed -= 1
            if not self.armed:
                self.buttons["quit"].setTitle_("⏻ Tắt")
        try:
            s = fetch_state()
            self.fails = 0
        except Exception:
            self.fails += 1
            self.status.setStringValue_("Mất kết nối với Bé Ba...")
            if self.fails > 6:  # Bé Ba đã tắt thì bảng cũng tắt theo
                A.NSApp.terminate_(None)
            return
        st = s["status"]
        self.paused, self.eyes_off = st == "tạm dừng", s["eyes"] == "tắt"
        self.dot.setTextColor_(status_color(st))
        self.status.setStringValue_(f"Bé Ba · {st}" + ("" if s["awake"] else "  (gọi \"Bé Ba\")" if "chờ" in st else ""))
        th = s["threshold"] or 0.03
        self.level.setDoubleValue_(min(1.0, s["level"] / (2 * th)))
        cpu = "?" if s["cpu"] is None else f"{s['cpu']:.0f}%"
        self.info.setStringValue_(f"CPU {cpu} · RAM {s['ram']} · mắt {'tắt' if self.eyes_off else 'bật'}")
        self.show_task(s.get("task") or {})
        m = s.get("metrics") or {}
        for key, f in self.sparks.items():
            f.setStringValue_(spark_line(key, m.get(key, []), m.get("disk_used", 0)))
        self.log.setStringValue_("\n".join(f"{e['t'][:5]} {e['who']}: {e['text'][:70]}" for e in s["log"][-3:]))
        self.buttons["pause"].setTitle_("▶ Nghe" if self.paused else "⏸ Dừng")
        self.buttons["eyes"].setTitle_("👁 Bật" if self.eyes_off else "👁 Tắt")


BARS = "▁▂▃▄▅▆▇█"
NAMES = {"cpu": "CPU ", "gpu": "GPU ", "ram": "RAM ", "disk_io": "ĐĨA"}


def spark_line(key: str, vals: list, disk_used: float = 0, width: int = 30) -> str:
    """Một dòng biểu đồ chữ: tên, 30 ô gần nhất (cao thấp theo %), số hiện tại."""
    vals = list(vals)[-width:]
    top = 100.0 if key != "disk_io" else max(50.0, max(vals or [0]))  # ổ đĩa tính theo MB/giây
    line = "".join(BARS[min(7, int(v / top * 7.99))] for v in vals).rjust(width, " ")
    now = vals[-1] if vals else 0
    tail = f"{now:3.0f}MB/s đầy{disk_used:3.0f}%" if key == "disk_io" else f"{now:3.0f}%"
    return f"{NAMES[key]} {line} {tail}"


TASK_LOOK = {"đang làm": ("⏳", (1.0, 0.8, 0.3)), "xong": ("✅", (0.4, 0.9, 0.5)), "chưa được": ("❌", (1.0, 0.45, 0.4)),
             "chờ anh xác nhận": ("❓", (1.0, 0.8, 0.3)), "anh đánh dấu sai": ("👎", (1.0, 0.45, 0.4)),
             "chưa gọi tên": ("🔇", (0.75, 0.75, 0.75))}


def task_text(t: dict) -> str:
    if not t:
        return "Chưa có việc nào. Gọi \"Bé Ba\" hoặc gõ bên dưới."
    icon = TASK_LOOK.get(t.get("trang_thai"), ("•",))[0]
    took = t["giay"] if t.get("trang_thai") == "đang làm" else round(t.get("ms", 0) / 1000, 1)
    head = f"{icon} \"{t.get('nghe', '')[:45]}\" → {t.get('viec', '')}"
    tail = f"{t.get('trang_thai')} ({took}s)" + (f": {t['tra_loi'][:80]}" if t.get("tra_loi") else "")
    return head + "\n" + tail


def main():
    app = A.NSApplication.sharedApplication()
    app.setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)  # không hiện trên Dock
    ctl = Controller.alloc().init()
    app.run()
    return ctl


if __name__ == "__main__":
    main()
