"""Nhớ từng người: khuôn mặt (OpenCV YuNet + SFace) + ghi chú riêng cho mỗi người trong vault/people."""
import json
import math
import time
from datetime import datetime
from pathlib import Path

from . import config
from .text import fold, nfc, slug

THRESHOLD = 0.363  # ngưỡng cosine khuyến nghị của SFace để coi là cùng một người
ZOO = "https://github.com/opencv/opencv_zoo/raw/main/models/"
YUNET = ("face_detection_yunet_2023mar.onnx", ZOO + "face_detection_yunet/face_detection_yunet_2023mar.onnx")
SFACE = ("face_recognition_sface_2021dec.onnx", ZOO + "face_recognition_sface/face_recognition_sface_2021dec.onnx")


def cosine(a, b) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0


class People:
    def __init__(self, vault: Path):
        self.dir = Path(vault) / "people"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.db = self.dir / "faces.json"  # dữ liệu sinh trắc học: chỉ lưu trên máy
        self.faces: dict[str, list[list[float]]] = json.loads(self.db.read_text()) if self.db.exists() else {}
        self._greeted: dict[str, float] = {}

    def names(self) -> list[str]:
        return sorted({p.stem for p in self.dir.glob("*.md")} | set(self.faces))

    def enroll(self, name: str, feat) -> int:
        name = nfc(name).strip()
        vecs = self.faces.setdefault(name, [])
        vecs.append([float(x) for x in feat])
        del vecs[:-10]  # giữ 10 mẫu mới nhất
        self.db.write_text(json.dumps(self.faces), encoding="utf-8")
        self.note(name, f"Ghi nhận khuôn mặt (mẫu thứ {len(vecs)}).")
        return len(vecs)

    def identify(self, feat) -> tuple[str | None, float]:
        best, score = None, -1.0
        for name, vecs in self.faces.items():
            for v in vecs:
                s = cosine(feat, v)
                if s > score:
                    best, score = name, s
        return (best, score) if score >= THRESHOLD else (None, score)

    def _path(self, name: str) -> Path:
        return self.dir / f"{slug(name)}.md"

    def note(self, name: str, text: str):
        p = self._path(name)
        if not p.exists():
            p.write_text(f"# {nfc(name)}\n\nThuộc: [[Bé Ba]]\n\n## Nhật ký\n", encoding="utf-8")
        with p.open("a", encoding="utf-8") as f:
            f.write(f"- {datetime.now():%Y-%m-%d %H:%M}: {nfc(text)}\n")

    def match_name(self, text: str) -> tuple[str | None, str]:
        """Tìm tên người đã biết ở đầu câu: "chị Lan thích hoa hồng" -> ("chị Lan", "thích hoa hồng")."""
        f = fold(text)
        for name in sorted(self.names(), key=len, reverse=True):
            n = fold(name)
            if f.startswith(n):
                return name, text[len(n):].strip(" ,.:")
        return None, text

    def should_greet(self, name: str, every: float = 4 * 3600) -> bool:
        now = time.time()
        if now - self._greeted.get(name, 0) < every:
            return False
        self._greeted[name] = now
        return True


class FaceEngine:
    def __init__(self):
        import urllib.request

        import cv2
        self.cv2 = cv2
        paths = []
        for fname, url in (YUNET, SFACE):
            p = config.MODELS / fname
            if not p.exists():
                p.parent.mkdir(parents=True, exist_ok=True)
                urllib.request.urlretrieve(url, p)
            paths.append(str(p))
        self.det = cv2.FaceDetectorYN.create(paths[0], "", (320, 320), 0.85)
        self.rec = cv2.FaceRecognizerSF.create(paths[1], "")

    def landmarks(self, frame):
        """5 điểm (2 mắt, mũi, 2 khoé miệng) của khuôn mặt lớn nhất, chỉ chạy bộ tìm mặt (nhẹ), hoặc None."""
        h, w = frame.shape[:2]
        self.det.setInputSize((w, h))
        _, faces = self.det.detect(frame)
        if faces is None or not len(faces):
            return None
        f = max(faces, key=lambda r: r[2] * r[3])
        return [(float(f[4 + 2 * i]), float(f[5 + 2 * i])) for i in range(5)]

    def embed(self, frame) -> list[tuple[tuple, list[float]]]:
        h, w = frame.shape[:2]
        self.det.setInputSize((w, h))
        _, faces = self.det.detect(frame)
        out = []
        for f in faces if faces is not None else []:
            feat = self.rec.feature(self.rec.alignCrop(frame, f))[0]
            out.append((tuple(int(x) for x in f[:4]), [float(x) for x in feat]))
        return out
