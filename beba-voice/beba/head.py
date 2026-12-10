"""Nhận gật đầu / lắc đầu từ 5 điểm mặt của YuNet (2 mắt, mũi, 2 khoé miệng), không cần thêm mô hình.

yaw (quay trái phải) = độ lệch ngang của mũi so với giữa 2 mắt, chia khoảng cách 2 mắt.
pitch (cúi ngẩng) = vị trí dọc của mũi giữa đường mắt và đường miệng.
Gật đầu: pitch lên xuống ít nhất 2 lần trong khoảng 1,5 giây, yaw gần như đứng yên; lắc đầu thì ngược lại.
"""
import collections


def head_angles(lm) -> tuple[float, float]:
    """lm: 5 điểm (mắt phải, mắt trái, mũi, miệng phải, miệng trái) dạng (x, y)."""
    (rx, ry), (lx, ly), (nx, ny), (mrx, mry), (mlx, mly) = lm
    ex, ey = (rx + lx) / 2, (ry + ly) / 2
    my = (mry + mly) / 2
    d = abs(lx - rx) or 1e-6
    return (nx - ex) / d, (ny - ey) / ((my - ey) or 1e-6)


def _reversals(xs, min_step: float) -> int:
    """Đếm số lần đổi chiều, bỏ qua rung nhỏ hơn min_step."""
    count, direction, anchor = 0, 0, xs[0]
    for x in xs[1:]:
        if abs(x - anchor) < min_step:
            continue
        d = 1 if x > anchor else -1
        if direction and d != direction:
            count += 1
        direction, anchor = d, x
    return count


class HeadGesture:
    def __init__(self, window=1.5, nod_amp=0.08, shake_amp=0.15):
        self.window, self.nod_amp, self.shake_amp = window, nod_amp, shake_amp
        self.hist = collections.deque()
        self.cool_until = 0.0

    def update(self, yaw: float, pitch: float, t: float) -> str | None:
        self.hist.append((t, yaw, pitch))
        while t - self.hist[0][0] > self.window:
            self.hist.popleft()
        if t < self.cool_until or len(self.hist) < 5:
            return None
        ys, ps = [h[1] for h in self.hist], [h[2] for h in self.hist]
        yr, pr = max(ys) - min(ys), max(ps) - min(ps)
        pn, yn = pr / self.nod_amp, yr / self.shake_amp  # biên độ so với ngưỡng của từng kiểu
        found = None
        if pn >= 1 and pn > 1.5 * yn and _reversals(ps, self.nod_amp / 2) >= 2:
            found = "gật"
        elif yn >= 1 and yn > 1.5 * pn and _reversals(ys, self.shake_amp / 2) >= 2:
            found = "lắc"
        if found:
            self.hist.clear()
            self.cool_until = t + 1.5
        return found
