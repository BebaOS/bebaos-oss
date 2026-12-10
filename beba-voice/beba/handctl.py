"""Điều khiển máy bằng tay qua camera, giống thao tác trên bàn di chuột (trackpad) của Mac.

- Xòe tay, giữ yên khoảng 0,8 giây: gọi Bé Ba.
- Xòe tay, lướt nhanh sang trái / phải: chuyển desktop (Spaces) như vuốt 3 ngón trên trackpad.
- Giơ ngón trỏ (chỉ tay): con trỏ chuột đi theo tay.
- Đang chỉ tay mà chụm ngón cái vào ngón trỏ: bấm chuột.
- Đang chỉ tay mà nắm tay lại: giữ chuột (kéo cửa sổ, kéo tệp); xòe / mở tay ra: thả.
- Phóng to / thu nhỏ (Command + / Command -), giống chụm 2 ngón trên trackpad:
  1 tay: đang nắm tay mà xòe ra là phóng to, đang xòe mà nắm lại là thu nhỏ (khi không điều khiển chuột);
  2 tay: xòe cả 2 tay, kéo xa nhau là phóng to, đưa lại gần là thu nhỏ.

Chỉ có logic, không đụng tới chuột thật: trả về danh sách hành động để beba/mac.py thực hiện.
"""
import collections
import math

from .gestures import classify


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


class HandControl:
    def __init__(self, swipe_dist=0.22, swipe_time=0.5, hold_wake=0.8, smooth=0.4, box=(0.2, 0.8)):
        self.swipe_dist, self.swipe_time, self.hold_wake = swipe_dist, swipe_time, hold_wake
        self.smooth, self.box = smooth, box
        self.palm = collections.deque()  # (thời điểm, x lòng bàn tay) khi đang xòe tay
        self.still_since = None
        self.cursor = None  # vị trí con trỏ (0..1) đã làm mượt
        self.pointing_at = -1e9  # lần gần nhất thấy chỉ tay
        self.dragging = self.pinched = False
        self.cool_until = 0.0
        self.zoom_ref, self.zoom_kind, self.zoom_at = None, None, -1e9

    def _zoom(self, kind: str, value: float, t: float, step: float) -> list:
        """Mỗi lần khoảng cách đổi quá `step` lần so với mốc thì phóng / thu 1 nấc, rồi lấy mốc mới."""
        if self.zoom_kind != kind or self.zoom_ref is None:
            self.zoom_kind, self.zoom_ref = kind, value
            return []
        r = value / (self.zoom_ref or 1e-6)
        if t - self.zoom_at < 0.35 or step > r > 1 / step:
            return []
        self.zoom_ref, self.zoom_at = value, t
        return [("zoom", "in" if r > 1 else "out")]
    def _to_screen(self, p):
        lo, hi = self.box  # vùng giữa khung hình ứng với cả màn hình, khỏi phải với tay ra mép
        x = 1 - p[0]  # camera như gương: tay sang phải thì chuột sang phải
        return (min(1, max(0, (x - lo) / (hi - lo))), min(1, max(0, (p[1] - lo) / (hi - lo))))

    def _release(self) -> list:
        out = [("up",)] if self.dragging else []
        self.dragging = self.pinched = False
        return out

    def update(self, pts, t: float, second=None) -> list[tuple]:
        if not pts:
            self.palm.clear()
            self.still_since, self.cursor, self.zoom_kind = None, None, None
            return self._release()
        g = classify(pts)
        out = []
        size = _d(pts[0], pts[9]) or 1e-6  # cổ tay tới gốc ngón giữa: để tay gần hay xa camera đều đúng

        if second and g == "xòe tay" and classify(second) == "xòe tay":  # 2 tay xòe: phóng to / thu nhỏ
            self.palm.clear()
            self.still_since = None
            return self._release() + self._zoom("2 tay", _d(pts[9], second[9]), t, 1.25)
        pointer_live = g == "chỉ tay" or self.dragging or t - self.pointing_at < 0.6
        if pointer_live:
            self.zoom_kind = None
        elif g in ("xòe tay", "nắm tay"):  # 1 tay: nắm <-> xòe đổi độ mở bàn tay
            spread = sum(_d(pts[4], pts[k]) for k in (8, 12, 16, 20)) / 4 / size
            if z := self._zoom("1 tay", spread, t, 1.6):
                self.palm.clear()
                self.still_since = t + 2.0  # vừa phóng / thu xong thì đừng hiểu xòe yên là gọi Bé Ba
                return self._release() + z

        if g == "xòe tay":
            out += self._release()
            x = 1 - pts[9][0]
            self.palm.append((t, x))
            while self.palm and t - self.palm[0][0] > self.swipe_time:
                self.palm.popleft()
            dx = x - self.palm[0][1]
            if abs(dx) >= self.swipe_dist and t >= self.cool_until:
                # như trackpad: vuốt sang trái là sang desktop bên phải
                out.append(("space", "right" if dx < 0 else "left"))
                self.palm.clear()
                self.still_since, self.cool_until = None, t + 1.0
                return out
            moving = max(p[1] for p in self.palm) - min(p[1] for p in self.palm) > 0.05
            if moving or self.still_since is None:
                self.still_since = t
            elif t - self.still_since >= self.hold_wake:
                out.append(("wake",))
                self.still_since = t + 1e9  # gọi 1 lần cho mỗi lần giơ tay
            return out
        self.palm.clear()
        self.still_since = None

        if g == "chỉ tay" or (self.dragging and g == "nắm tay") or t - self.pointing_at < 0.4:
            if g == "chỉ tay":
                self.pointing_at = t
            sx, sy = self._to_screen(pts[9])  # gốc ngón giữa: không nhảy khi đổi chỉ tay <-> nắm tay
            if self.cursor is None:
                self.cursor = (sx, sy)
            a = self.smooth
            self.cursor = (self.cursor[0] + a * (sx - self.cursor[0]), self.cursor[1] + a * (sy - self.cursor[1]))
            out.append(("move", *self.cursor))
            pinch = _d(pts[4], pts[8]) / size < 0.35
            if pinch and not self.pinched and not self.dragging:
                out.append(("click",))
            self.pinched = pinch
            if g == "nắm tay" and not self.dragging and t - self.pointing_at < 0.6:
                self.dragging = True
                out.append(("down",))
            return out
        return out + self._release()
