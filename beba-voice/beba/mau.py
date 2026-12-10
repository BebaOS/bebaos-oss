"""Nhận biết màu ở giữa khung hình camera (vật anh đưa ra trước mặt), đo bằng OpenCV, không cần não."""


def color_name(h: float, s: float, v: float) -> str:
    """Màu theo HSV của OpenCV (H 0-180, S và V 0-255)."""
    if v < 50:
        return "đen"
    if s < 40:
        return "trắng" if v > 200 else "xám" if v > 90 else "xám đậm"
    if (h < 22 or h >= 170) and v < 140 and s > 80:
        return "nâu" if h < 22 else "đỏ sẫm"
    for top, name in ((8, "đỏ"), (20, "cam"), (34, "vàng"), (85, "xanh lá"), (100, "xanh ngọc"), (128, "xanh dương"),
                      (148, "tím"), (170, "hồng"), (181, "đỏ")):
        if h < top:
            return ("nhạt " if s < 90 and v > 180 else "") + name if name != "đỏ" or s >= 90 else "hồng"
    return "không rõ"


def center_color(frame) -> str:
    """Màu chiếm nhiều nhất ở 30% giữa khung hình (frame BGR của OpenCV)."""
    import cv2
    import numpy as np
    h, w = frame.shape[:2]
    roi = frame[int(h * .35):int(h * .65), int(w * .35):int(w * .65)]
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV).reshape(-1, 3)
    names = [color_name(*px) for px in hsv[:: max(1, len(hsv) // 400)]]  # lấy mẫu ~400 điểm cho nhanh
    vals, counts = np.unique(names, return_counts=True)
    order = counts.argsort()[::-1]
    main = vals[order[0]]
    second = vals[order[1]] if len(order) > 1 and counts[order[1]] > 0.3 * counts[order[0]] else None
    return main + (f", có lẫn {second}" if second else "")
