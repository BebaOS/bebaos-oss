"""Tai: thu âm từ micro, tự cắt khi im lặng, chuyển giọng nói thành chữ bằng Whisper (MLX)."""
import collections
import os
import queue
import re
import struct
import sys
import time

from . import config
from .text import fold, strip_cjk

# Câu Whisper hay bịa khi phòng im / có tiếng ồn (học từ phụ đề YouTube), so trên chữ đã bỏ dấu.
HALLUCINATIONS = ("cam on cac ban da theo doi", "subscribe", "dang ky kenh", "ghien mi go",
                  "khong bo lo nhung video", "hen gap lai cac ban", "thank you for watching",
                  "thanks for watching", "like and subscribe")
MIN_SPEECH = 0.3  # giây tiếng to tối thiểu mới đem đi nhận dạng
TH_MIN, TH_MAX = 0.01, 0.035  # ngưỡng micro luôn nằm trong khoảng này


def adapt(noise: float, level: float, rate: float = 0.05) -> tuple[float, float]:
    """Cập nhật tiếng ồn nền (trung bình trượt) khi không ai nói; trả về (ồn mới, ngưỡng mới = 3 lần ồn)."""
    noise = (1 - rate) * noise + rate * level
    return noise, min(TH_MAX, max(TH_MIN, 3 * noise))

RATE, BLOCK = 16000, 480  # 30 ms mỗi khối


def stt_options() -> dict:
    opts = {"initial_prompt": config.STT_PROMPT, "condition_on_previous_text": False}
    if config.STT_LANG != "auto":
        opts["language"] = config.STT_LANG
    return opts


EDGE_BIN = config.ROOT / "edge" / "target" / "release" / "beba-edge"


def _exact(stream, n: int) -> bytes:
    data = stream.read(n)
    if len(data) != n:
        raise EOFError
    return data


def edge_messages(stream):
    """Đọc tin nhắn từ beba-edge (Rust): ("L", mức, ngưỡng, đang nói) hoặc ("S", mảng float32 16 kHz)."""
    import numpy as np
    try:
        while kind := stream.read(1):
            if kind == b"L":
                level, th, speaking = struct.unpack("<ffB", _exact(stream, 9))
                yield "L", level, th, bool(speaking)
            elif kind == b"S":
                n = struct.unpack("<I", _exact(stream, 4))[0]
                yield "S", np.frombuffer(_exact(stream, 4 * n), dtype="<f4")
            else:
                return  # lệch luồng dữ liệu: dừng, Ears sẽ báo lỗi
    except EOFError:
        return


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", fold(text).lower())


_FR = {"vous", "nous", "est", "les", "des", "une", "pas", "pour", "avec", "merci", "bonjour", "c'est", "je", "tu", "il"}


def _foreign(text: str) -> bool:
    """Câu toàn chữ không dấu mà có từ tiếng Pháp quen thuộc (ép nghe tiếng Việt vẫn có lúc ra câu Pháp bịa)."""
    words = re.findall(r"[\w']+", text.lower())
    return bool(words) and not re.search(r"[À-ỹ]", text) and sum(w in _FR for w in words) >= 1 and \
        not any(w in ("be", "ba", "anh", "em") for w in words)


def clean_transcript(text: str, prompt: str = config.STT_PROMPT) -> str | None:
    """Bỏ câu Whisper bịa: câu phụ đề quen thuộc, câu đọc lại gợi ý STT_PROMPT, hoặc một từ lặp đi lặp lại."""
    text = strip_cjk(text)
    words = _words(text)
    if not words:
        return None
    joined = " ".join(words)
    if any(h in joined for h in HALLUCINATIONS):
        return None
    hint = set(_words(prompt))
    # tên gọi "Bé Ba", "anh", "em" không tính: "Bé Ba bật Wi-Fi" là lệnh thật dù toàn chữ có trong gợi ý
    core = [w for w in words if w not in ("be", "ba", "anh", "em")]
    if len(core) >= 3 and sum(w in hint for w in core) / len(core) >= 0.75:
        return None  # gần như toàn chữ trong câu gợi ý: Whisper đang đọc lại gợi ý
    if len(words) >= 4 and len(set(words)) <= 2:
        return None  # "anh, anh, anh, anh"
    return text


class Ears:
    def __init__(self, model: str = config.WHISPER_MODEL, rtsp: str | None = None):
        """rtsp=None: micro của máy; rtsp="rtsp://...": nghe qua micro camera an ninh."""
        import numpy as np
        self.np, self.model = np, model
        self.q: queue.Queue = queue.Queue()
        self.level, self.edge = 0.0, None  # mức micro gần nhất, bảng điều khiển hiển thị
        # beba-edge (Rust) chỉ dùng trên Ubuntu / Windows khi anh bật BEBA_EDGE=1. Trên Mac nó nghe lọt cả
        # giọng Bé Ba (câu tới sau lúc xoá âm cũ) nên kém chuẩn hơn Python: không dùng.
        if (not rtsp and sys.platform != "darwin" and os.environ.get("BEBA_EDGE") == "1"
                and EDGE_BIN.exists() and self._start_edge()):
            return
        if rtsp:
            import subprocess
            import threading
            self.proc = subprocess.Popen(["ffmpeg", "-loglevel", "quiet", "-rtsp_transport", "tcp", "-i", rtsp,
                                          "-vn", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"], stdout=subprocess.PIPE)

            def pump():
                while chunk := self.proc.stdout.read(BLOCK * 4):
                    if len(chunk) == BLOCK * 4:
                        self.q.put(np.frombuffer(chunk, dtype=np.float32).copy())
            threading.Thread(target=pump, daemon=True).start()
        else:
            import sounddevice as sd
            self.stream = sd.InputStream(samplerate=RATE, channels=1, blocksize=BLOCK, dtype="float32",
                                         callback=lambda d, *_: self.q.put(d[:, 0].copy()))
            self.stream.start()
        self.threshold = self._calibrate()

    def _start_edge(self, wait: float = 5.0) -> bool:
        """Nghe bằng beba-edge (Rust): micro, ngưỡng tự chỉnh, cắt câu đều làm bên Rust; Python chỉ còn Whisper."""
        import subprocess
        import threading
        self.edge = subprocess.Popen([str(EDGE_BIN)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.segs: queue.Queue = queue.Queue()
        self.speaking, self.threshold, self._last_return = False, 0.0, time.time()

        def pump():
            for m in edge_messages(self.edge.stdout):
                if m[0] == "L":
                    _, self.level, self.threshold, self.speaking = m
                else:
                    self.segs.put(m[1])
        threading.Thread(target=pump, daemon=True).start()
        end = time.time() + wait
        while time.time() < end and self.edge.poll() is None and not self.threshold:
            time.sleep(0.1)
        if self.threshold:
            print("[tai] Đang nghe bằng beba-edge (Rust).")
            return True
        print("[tai] beba-edge không chạy được, quay về nghe bằng Python.")
        self.edge.kill()
        self.edge = None
        return False

    def _listen_edge(self, max_wait: float):
        if time.time() - self._last_return > 1.0:  # Python vừa bận nghĩ / nói: bỏ câu cũ (có cả tiếng Bé Ba)
            while not self.segs.empty():
                self.segs.get_nowait()
        start = time.time()
        while True:
            try:
                audio = self.segs.get(timeout=0.1)
                break
            except queue.Empty:
                if self.edge.poll() is not None:
                    raise RuntimeError("beba-edge đã dừng")
                if time.time() - start > max_wait and not self.speaking:
                    self._last_return = time.time()
                    return None
        result = self._transcribe(audio)
        self._last_return = time.time()
        return result

    def _calibrate(self, seconds: float = 1.0) -> float:
        rms = [float(self.np.sqrt((self.q.get() ** 2).mean())) for _ in range(int(seconds * RATE / BLOCK))]
        self.noise = sum(rms) / len(rms)
        # gấp 3 lần tiếng ồn nền, nhưng không quá TH_MAX: lúc hiệu chỉnh mà ồn thì giọng nói thường vẫn nghe được
        return min(TH_MAX, max(TH_MIN, 3 * self.noise))

    def _drain(self):
        while not self.q.empty():
            self.q.get_nowait()

    def listen(self, max_wait: float = 2.0, silence: float = 0.6, max_len: float = 15.0):
        """Chờ tối đa max_wait giây để có người nói; trả về (văn bản, ngôn ngữ) hoặc None."""
        if self.edge:
            return self._listen_edge(max_wait)
        self._drain()  # bỏ phần âm thanh cũ (kể cả tiếng Bé Ba vừa nói)
        pre = collections.deque(maxlen=10)
        start, buf, quiet, loud_n = time.time(), [], 0.0, 0
        while True:
            block = self.q.get()
            self.level = float(self.np.sqrt((block ** 2).mean()))
            loud = self.level > self.threshold
            if not buf:
                pre.append(block)
                if loud:
                    buf = list(pre)
                    continue
                self.noise, self.threshold = adapt(self.noise, self.level)  # phòng ồn lên / êm đi thì ngưỡng theo
                if time.time() - start > max_wait:
                    return None
                continue
            buf.append(block)
            loud_n += loud
            quiet = 0.0 if loud else quiet + BLOCK / RATE
            if quiet >= silence or len(buf) * BLOCK / RATE >= max_len:
                break
        audio = self.np.concatenate(buf)
        if len(audio) < RATE * 0.4 or (loud_n + 1) * BLOCK / RATE < MIN_SPEECH:
            return None  # chỉ là tiếng động ngắn, không phải câu nói
        return self._transcribe(audio)

    def _faster_whisper(self, audio) -> dict:
        """Linux / Windows: faster-whisper trên CPU (int8), trả về cùng dạng kết quả như mlx_whisper."""
        if getattr(self, "_fw", None) is None:
            from faster_whisper import WhisperModel
            self._fw = WhisperModel(self.model, device="cpu", compute_type="int8")
        o = stt_options()
        segs, info = self._fw.transcribe(audio, language=o.get("language"), initial_prompt=o.get("initial_prompt"),
                                         condition_on_previous_text=False, vad_filter=True)
        segs = [{"text": s.text, "no_speech_prob": s.no_speech_prob, "avg_logprob": s.avg_logprob,
                 "compression_ratio": s.compression_ratio} for s in segs]
        return {"segments": segs, "language": info.language}

    def _transcribe(self, audio):
        if sys.platform == "darwin":
            import mlx_whisper
            r = mlx_whisper.transcribe(audio, path_or_hf_repo=self.model, **stt_options())
        else:
            r = self._faster_whisper(audio)
        segs = [s for s in r.get("segments", [])
                if not (s.get("no_speech_prob", 0) > 0.6 and s.get("avg_logprob", 0) < -0.8)
                and s.get("compression_ratio", 0) < 2.4]
        if r.get("language", "vi") not in ("vi", "en"):
            return None  # Bé Ba chỉ nghe tiếng Việt, tiếng Anh; tiếng khác là Whisper nghe bịa ("DJ Young vous...")
        text = clean_transcript(" ".join(s.get("text", "") for s in segs) if "segments" in r else r.get("text", ""))
        if text and _foreign(text):
            return None
        return (text, r.get("language", "vi")) if text else None
