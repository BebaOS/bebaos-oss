"""Mắt: một nguồn hình (camera máy hoặc camera an ninh RTSP) chạy nền.
Đo chuyển động, nhận cử chỉ tay, nhận diện khuôn mặt, đọc chữ. Sự kiện đẩy vào hàng đợi chung `bus`."""
import queue
import threading
import sys
import time

from . import config
from .gestures import classify
from .text import fold

HAND_MODEL = config.MODELS / "hand_landmarker.task"
HAND_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task"


def load_hands():
    """MediaPipe Tasks HandLandmarker (API mới, mediapipe >= 0.10); tự tải mô hình lần đầu."""
    import urllib.request

    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision
    if not HAND_MODEL.exists():
        HAND_MODEL.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(HAND_URL, HAND_MODEL)
    lm = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(HAND_MODEL)), num_hands=2, min_hand_detection_confidence=0.6))

    def detect(rgb):
        res = lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        return [[(p.x, p.y) for p in h] for h in res.hand_landmarks] or None  # tối đa 2 tay
    return detect


class Eyes:
    def __init__(self, source=config.CAMERA_INDEX, name="máy", bus=None, people=None, gestures=True, faces_every=15,
                 hand_control=False):
        import cv2
        self.cv2, self.source, self.name = cv2, source, name
        self.cap = cv2.VideoCapture(source)
        if not self.cap.isOpened():
            raise RuntimeError(f"Không mở được camera {name} (kiểm tra quyền Camera / địa chỉ RTSP).")
        self.bus = bus if bus is not None else queue.Queue()
        self.people, self.faces, self.hands = people, None, None
        self.faces_every = faces_every
        if people is not None:
            try:
                from .people import FaceEngine
                self.faces = FaceEngine()
            except Exception as e:
                print(f"[mắt {name}] Tắt nhận diện khuôn mặt: {e}")
        if gestures:
            try:
                self.hands = load_hands()
            except Exception as e:  # thiếu mediapipe: vẫn chạy, chỉ tắt cử chỉ
                print(f"[mắt {name}] Tắt nhận dạng cử chỉ: {e}")
        self.frame, self.motion, self.gesture, self.last_faces = None, 0.0, None, []
        self.last_names: list = []  # tên ứng với từng khuôn mặt trong last_faces (None = chưa quen)
        self.hand = None  # (thời điểm, 21 điểm tay, cử chỉ) gần nhất, để vẽ lên khung xem trước
        self._emitted: dict = {}
        self.lock = threading.Lock()
        self.running, self.paused = True, False
        self.watch_head_until = 0.0  # Bé Ba đang chờ anh gật / lắc đầu tới lúc này
        self.head = None
        self.handctl = None
        if hand_control and self.hands:
            from .handctl import HandControl
            self.handctl, self.hand_seen = HandControl(), 0.0
        threading.Thread(target=self._loop, daemon=True).start()

    def _emit(self, kind: str, data=None, every: float = 0, key=None):
        k, now = (kind, key), time.time()
        if now - self._emitted.get(k, 0) >= every:
            self._emitted[k] = now
            self.bus.put((kind, self.name, data))

    def _loop(self):
        cv2, prev, n, cand, streak, fails = self.cv2, None, 0, None, 0, 0
        while self.running:
            if self.paused:  # tắt mắt: nhả camera thật (đèn camera tắt), bật lại thì mở lại
                if self.cap is not None:
                    self.cap.release()
                    self.cap = None
                    with self.lock:
                        self.frame, self.last_faces = None, []
                time.sleep(0.3)
                continue
            if self.cap is None:
                self.cap = cv2.VideoCapture(self.source)
            ok, frame = self.cap.read()
            if not ok:
                fails += 1
                time.sleep(0.5)
                if fails > 20 and isinstance(self.source, str):  # camera wifi rớt mạng: kết nối lại
                    self.cap.release()
                    self.cap, fails = cv2.VideoCapture(self.source), 0
                continue
            fails = 0
            gray = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(frame, (320, 180)), cv2.COLOR_BGR2GRAY), (21, 21), 0)
            motion = float(cv2.absdiff(gray, prev).mean() / 255) if prev is not None else 0.0
            prev, n = gray, n + 1
            if motion > 0.03:
                self._emit("motion", round(motion, 3), every=30)
            g = None
            # có tay trong 1 giây gần đây thì nhìn tay mỗi 2 khung (chuột mượt hơn), không thì mỗi 3 khung cho nhẹ máy
            every = 2 if self.handctl and time.time() - self.hand_seen < 1 else 3
            if self.hands and n % every == 0:
                both = self.hands(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)) or []
                pts, second = (both + [None, None])[:2]
                if pts:
                    self.hand = (time.time(), [h for h in (pts, second) if h], classify(pts))
                if self.handctl:
                    now = time.time()
                    self.hand_seen = now if pts else self.hand_seen
                    for act in self.handctl.update(pts, now, second):
                        self.bus.put(("hand", self.name, act))
                g = classify(pts) if pts else None
                streak = streak + 1 if g and g == cand else 1
                cand = g
                if g and streak == 3:  # giữ nguyên cử chỉ khoảng 0,3 giây mới tính
                    self._emit("gesture", g, every=20, key=g)  # tránh đánh thức lặp lại khi anh để tay yên
            if self.faces and n % 2 == 0 and time.time() < self.watch_head_until:  # chỉ khi đang chờ xác nhận
                from .head import HeadGesture, head_angles
                self.head = self.head or HeadGesture()
                lm = self.faces.landmarks(cv2.resize(frame, (frame.shape[1] // 2, frame.shape[0] // 2)))
                if lm and (nod := self.head.update(*head_angles(lm), time.time())):
                    self.bus.put(("head", self.name, nod))
            faces = None
            if self.faces and n % self.faces_every == 0:
                faces = self.faces.embed(frame)
                names = []
                for _, feat in faces:
                    who, _ = self.people.identify(feat)
                    names.append(who)
                    if who:
                        self._emit("known", who, every=600, key=who)
                    else:
                        self._emit("stranger", cv2.imencode(".jpg", frame)[1].tobytes(), every=60)
            with self.lock:
                self.frame, self.motion = frame, motion
                if g:
                    self.gesture = (g, time.time())
                if faces is not None:
                    self.last_faces, self.last_names = faces, names

    def largest_face(self):
        with self.lock:
            faces = list(self.last_faces)
        if not faces and self.faces and self.frame is not None:
            faces = self.faces.embed(self.frame)
        return max(faces, key=lambda f: f[0][2] * f[0][3])[1] if faces else None

    def describe_state(self) -> str:
        with self.lock:
            m, g, nf, names = self.motion, self.gesture, len(self.last_faces), list(self.last_names)
        level = "mạnh" if m > 0.04 else "nhẹ" if m > 0.01 else "không có"
        recent = f"; cử chỉ gần nhất: {g[0]}" if g and time.time() - g[1] < 10 else ""
        known = sorted({n for n in names if n})
        who = (f"; nhận ra: {', '.join(known)}" if known else "") + \
            (f"; {sum(1 for n in names if not n)} người chưa quen (không đoán tên)" if any(not n for n in names) else "")
        return f"Camera {self.name}: chuyển động {level}; số khuôn mặt: {nf}{who}{recent}."

    def preview(self, width: int = 480) -> bytes:
        """Ảnh xem trước: khung mặt (xanh = người quen, cam = chưa quen), điểm tay và cử chỉ Bé Ba đang ghi nhận."""
        cv2 = self.cv2
        with self.lock:
            frame, faces, names, hand = self.frame, list(self.last_faces), list(self.last_names), self.hand
        if frame is None:
            raise RuntimeError("Camera chưa có hình.")
        h, w = frame.shape[:2]
        s = width / w
        img = cv2.resize(frame, (width, int(h * s)))
        mirror = isinstance(self.source, int)  # camera máy hiện như gương cho dễ nhìn
        if mirror:
            img = cv2.flip(img, 1)

        def X(x):
            return width - x if mirror else x
        for i, ((x, y, fw, fh), _) in enumerate(faces):
            who = names[i] if i < len(names) else None
            color = (80, 220, 80) if who else (0, 160, 255)
            x1, x2 = sorted((X(int(x * s)), X(int((x + fw) * s))))
            y1, y2 = int(y * s), int((y + fh) * s)
            cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
            cv2.putText(img, fold(who) if who else "?", (x1, max(12, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
        if hand and time.time() - hand[0] < 1.0:
            ih, iw = img.shape[:2]
            for hp in hand[1]:
                for px, py in hp:
                    cv2.circle(img, (X(int(px * iw)), int(py * ih)), 3, (255, 200, 60), -1)
            wx, wy = hand[1][0][0]
            cv2.putText(img, fold(hand[2]), (X(int(wx * iw)) - 30, min(ih - 6, int(wy * ih) + 18)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 200, 60), 2)
        return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes()

    def jpeg(self) -> bytes:
        with self.lock:
            frame = self.frame
        if frame is None:
            raise RuntimeError("Camera chưa có hình.")
        return self.cv2.imencode(".jpg", frame)[1].tobytes()

    def ocr(self) -> str:
        if sys.platform != "darwin":
            from .may import ocr_image
            return ocr_image(self.jpeg())
        from io import BytesIO

        from ocrmac import ocrmac
        from PIL import Image
        lines = ocrmac.OCR(Image.open(BytesIO(self.jpeg())), language_preference=["vi-VT", "en-US"]).recognize()
        return " ".join(t for t, conf, _ in lines if conf > 0.3)

    def close(self):
        self.running = False
        if self.cap is not None:
            self.cap.release()
