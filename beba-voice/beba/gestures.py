"""Nhận dạng cử chỉ tay từ 21 điểm mốc MediaPipe (toạ độ chuẩn hoá x, y)."""
import math

TIPS, PIPS = (8, 12, 16, 20), (6, 10, 14, 18)


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def fingers(pts) -> tuple[bool, list[bool]]:
    four = [pts[t][1] < pts[p][1] for t, p in zip(TIPS, PIPS)]  # đầu ngón cao hơn khớp giữa
    thumb = _d(pts[4], pts[17]) > 1.2 * _d(pts[2], pts[17])      # ngón cái chìa xa lòng bàn tay
    return thumb, four


def classify(pts) -> str:
    thumb, (i, m, r, p) = fingers(pts)
    if all((i, m, r, p)) and thumb:
        return "xòe tay"
    if not any((i, m, r, p)):
        return "like" if thumb and pts[4][1] < pts[2][1] else "nắm tay"
    if i and m and not r and not p:
        return "chữ V"
    if i and not m and not r and not p:
        return "chỉ tay"
    return f"{sum((thumb, i, m, r, p))} ngón"
