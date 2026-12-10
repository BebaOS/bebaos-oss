"""Miệng: tiếng Việt đọc bằng VieNeu-TTS giọng miền Nam, tiếng Anh đọc bằng Kokoro giọng Mỹ (cả hai offline).
Câu nào cũng được chuẩn hoá (số, ngày, giờ, đơn vị, viết tắt) và luôn mở đầu "Dạ / Thưa" khi nói tiếng Việt."""
import queue
import subprocess
import sys
import tempfile
import threading

from . import config
from .speech_text import expand_abbr, sentences, southern, split_lang
from .text import detect_lang, nfc

SR = 48000
STOP = threading.Event()  # stop() đặt cờ này: ngừng nói ngay (anh xòe tay trước camera hoặc bấm Dừng)
speaking = threading.Event()


def stop():
    if speaking.is_set():
        STOP.set()


def _wait_proc(p: subprocess.Popen):
    """Chờ tiến trình phát tiếng xong, hoặc tắt nó khi anh bảo dừng."""
    while p.poll() is None:
        if STOP.is_set():
            p.terminate()
            return
        STOP.wait(0.05)
KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_FILES = ("kokoro-v1.0.int8.onnx", "voices-v1.0.bin")

# Chỉ hạ chữ hoa đầu câu với từ thông dụng; tên riêng (Đà Lạt, Bé Ba, HDMI...) giữ nguyên
_COMMON = {"em", "anh", "chị", "không", "có", "đã", "đang", "hiện", "hôm", "bây", "vâng", "được", "rồi", "tôi",
           "mình", "cái", "việc", "theo", "nếu", "khi", "vì", "để", "trời", "giờ", "camera", "chế", "đây", "đó"}


def polite(text: str, lang: str | None = None) -> str:
    """Câu tiếng Việt luôn mở đầu bằng "Dạ" hoặc "Thưa"."""
    t = nfc(text).strip()
    if not t or (lang or detect_lang(t)) != "vi" or t.lower().startswith(("dạ", "thưa")):
        return t
    if t.split()[0].strip(",.!?").lower() in _COMMON:
        t = t[0].lower() + t[1:]
    return "Dạ, " + t


class _Engines:
    vi = en = norm = None

    def load(self):
        if self.vi is None:
            from sea_g2p import Normalizer
            from vieneu import Vieneu
            self.vi, self.norm = Vieneu(), Normalizer()
        if self.en is None:
            import urllib.request

            from kokoro_onnx import Kokoro
            d = config.MODELS / "kokoro"
            d.mkdir(parents=True, exist_ok=True)
            for f in KOKORO_FILES:
                if not (d / f).exists():
                    urllib.request.urlretrieve(KOKORO_URL + f, d / f)
            self.en = Kokoro(str(d / KOKORO_FILES[0]), str(d / KOKORO_FILES[1]))


_E = _Engines()


def warm_up():
    """Nạp sẵn giọng khi khởi động (lần đầu sẽ tải mô hình khoảng 700MB)."""
    if config.TTS == "vieneu":
        try:
            _E.load()
        except Exception as e:
            print(f"[miệng] Chưa nạp được VieNeu/Kokoro, sẽ dùng giọng macOS: {e}")


def prepare_vi(text: str) -> str:
    t = _E.norm.normalize(expand_abbr(text))
    return southern(t) if config.SOUTHERN_WORDS else t


def _synth(lang: str, text: str):
    import numpy as np
    if lang == "vi":
        return np.asarray(_E.vi.infer(prepare_vi(text), voice=config.VIENEU_VOICE), dtype=np.float32)
    import soxr
    a, sr = _E.en.create(text, voice=config.KOKORO_VOICE, speed=1.0, lang="en-us")
    return soxr.resample(a, sr, SR).astype(np.float32)


def _speak_neural(text: str, lang: str):
    """Tạo câu sau trong lúc phát câu trước để giảm thời gian chờ."""
    import numpy as np
    import sounddevice as sd
    _E.load()
    q: queue.Queue = queue.Queue(maxsize=2)
    gap = np.zeros(int(0.06 * SR), np.float32)

    def produce():
        try:
            for sent in sentences(text):
                if STOP.is_set():
                    break
                parts = [_synth(lg, t) for lg, t in split_lang(sent, default=lang)]
                q.put(np.concatenate([x for p in parts for x in (p, gap)]))
        except Exception as e:
            q.put(e)
        q.put(None)

    threading.Thread(target=produce, daemon=True).start()
    while (item := q.get()) is not None:
        if isinstance(item, Exception):
            raise item
        if STOP.is_set():
            continue  # bỏ các câu còn lại, vẫn rút hàng đợi cho luồng tạo giọng kết thúc
        sd.play(item, SR)
        end = len(item) / SR
        t0 = __import__("time").time()
        while __import__("time").time() - t0 < end and not STOP.is_set():
            STOP.wait(0.05)
        if STOP.is_set():
            sd.stop()


def _edge(text: str, lang: str) -> bool:
    with tempfile.NamedTemporaryFile(suffix=".mp3") as f:
        r = subprocess.run([sys.executable, "-m", "edge_tts", "--voice", config.EDGE_VOICE[lang],
                            f"--rate={config.EDGE_RATE}", f"--pitch={config.EDGE_PITCH}",
                            "--text", text, "--write-media", f.name], capture_output=True, timeout=30)
        if r.returncode != 0:
            return False
        _wait_proc(subprocess.Popen(["afplay", f.name]))
        return True


def say(text: str, lang: str | None = None):
    STOP.clear()
    speaking.set()
    try:
        _say(text, lang)
    finally:
        speaking.clear()


def _say(text: str, lang: str | None = None):
    lang = lang if lang in ("vi", "en") else detect_lang(text)
    print(f"Bé Ba: {text}")
    try:
        if config.TTS == "vieneu":
            return _speak_neural(text, lang)
        if config.TTS == "edge" and (_edge(text, lang) or _edge(text, lang)):
            return
    except Exception as e:
        print(f"[miệng] Lỗi giọng {config.TTS} ({e}), dùng giọng dự phòng của máy.")
    for lg, t in split_lang(text, default=lang):  # dự phòng: vẫn đọc tiếng Anh bằng giọng Anh
        if STOP.is_set():
            break
        cmd = ["say", "-v", config.VOICE[lg], t] if sys.platform == "darwin" else ["espeak-ng", "-v", lg, t]
        _wait_proc(subprocess.Popen(cmd))
