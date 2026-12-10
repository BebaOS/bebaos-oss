import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "Bé Ba"
VAULT = Path(os.getenv("BEBA_VAULT", ROOT / "vault"))

# Bộ não: "ollama" (miễn phí, chạy cục bộ) hoặc "anthropic" (trả phí theo token)
LLM_BACKEND = os.getenv("BEBA_LLM", "ollama")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
LLM_MODEL = os.getenv("BEBA_MODEL", "qwen2.5:3b")
VISION_MODEL = os.getenv("BEBA_VISION_MODEL", "moondream")
ANTHROPIC_MODEL = os.getenv("BEBA_CLAUDE_MODEL", "claude-haiku-5-5")

# Tai: mô hình Whisper chạy bằng MLX trên Apple Silicon
# large-v3-turbo nghe tiếng Việt đúng hơn hẳn bản small (đo trên máy anh: small nghe "Bé Ba ơi" thành "Để là ươi")
# Linux (BebaOS) dùng faster-whisper trên CPU: tên mô hình kiểu "small", "medium", "large-v3-turbo"
WHISPER_MODEL = os.getenv("BEBA_WHISPER", "mlx-community/whisper-large-v3-turbo" if __import__("sys").platform == "darwin"
                          else "small")
STT_LANG = os.getenv("BEBA_STT_LANG", "vi")  # "vi" chính xác nhất; "auto" nếu anh hay nói cả câu tiếng Anh
STT_PROMPT = os.getenv("BEBA_STT_PROMPT", "Bé Ba, anh, Upwork, RAG, Omni MKT, Mozart, Thùy Dung, Wi-Fi, Bluetooth.")  # từ hay dùng, giúp nghe đúng

# Miệng: giọng đọc có sẵn của macOS
VOICE = {"vi": os.getenv("BEBA_VOICE_VI", "Linh"), "en": os.getenv("BEBA_VOICE_EN", "Samantha")}

CAMERA_INDEX = int(os.getenv("BEBA_CAMERA", "0"))
FOLLOWUP_SECONDS = float(os.getenv("BEBA_FOLLOWUP", "20"))  # sau khi trả lời, nghe tiếp không cần gọi tên
COMMAND_WINDOW = float(os.getenv("BEBA_COMMAND_WINDOW", "60"))  # trong 60 giây sau lần nói chuyện, lệnh rõ ràng không cần gọi tên
HISTORY_TURNS = 8

# Giọng nói:
#   "vieneu" = VieNeu-TTS (offline, giọng miền Nam) cho tiếng Việt + Kokoro (offline, giọng Mỹ) cho tiếng Anh
#   "edge"   = giọng neural Microsoft (cần Internet)      "say" = giọng có sẵn của macOS
# Engine lỗi thì tự quay về "say" để Bé Ba không bị câm.
TTS = os.getenv("BEBA_TTS", "vieneu")
VIENEU_VOICE = os.getenv("BEBA_VIENEU_VOICE", "Thùy Dung")  # nữ miền Nam; khác: Thục Đoan, Mỹ Duyên, Kim Thanh
SOUTHERN_WORDS = os.getenv("BEBA_SOUTHERN", "1") == "1"   # đọc "ngàn" thay vì "nghìn"...
KOKORO_VOICE = os.getenv("BEBA_KOKORO_VOICE", "af_heart")  # nữ Mỹ; nam: am_michael
EDGE_VOICE = {"vi": os.getenv("BEBA_EDGE_VI", "vi-VN-HoaiMyNeural"), "en": os.getenv("BEBA_EDGE_EN", "en-US-JennyNeural")}
EDGE_RATE = os.getenv("BEBA_EDGE_RATE", "+0%")
EDGE_PITCH = os.getenv("BEBA_EDGE_PITCH", "+0Hz")

MODELS = Path(os.getenv("BEBA_MODELS", ROOT / "models"))  # BebaOS: ~/.local/share/bebaos/models (/opt chỉ đọc)
SECRETS = Path(os.getenv("BEBA_SECRETS", ROOT / "secrets.json"))  # camera, Home Assistant: KHÔNG đưa lên mạng

# Tự học liên tục: mỗi N giờ học hàng đợi; AUTO_APPROVE=1 thì tự duyệt điều đã qua kiểm chứng 2 nguồn
LEARN_EVERY_HOURS = float(os.getenv("BEBA_LEARN_EVERY", "6"))
MKT_MORNING_HOUR = int(os.getenv("BEBA_MKT_SANG", "8"))  # báo cáo sáng phòng MKT từ giờ này tới trưa
AUTO_APPROVE = os.getenv("BEBA_AUTO_APPROVE", "0") == "1"


def secrets() -> dict:
    return json.loads(SECRETS.read_text(encoding="utf-8")) if SECRETS.exists() else {}
CITY = os.getenv("BEBA_CITY", "Ho Chi Minh City")  # thời tiết mặc định (tên tiếng Anh cho Open-Meteo)
CITY_SAY = os.getenv("BEBA_CITY_SAY", "Sài Gòn")  # Bé Ba đọc tên này


def sys_platform() -> str:
    import sys
    return sys.platform
OWNER = os.getenv("BEBA_OWNER", "Dương")  # "nhớ mặt anh" không kèm tên thì lưu dưới tên này

# Gác cổng chạy nền (beba/canhgac.py)
GATE = os.getenv("BEBA_GATE", "1") != "0"  # theo dõi đăng nhập sai và người lạ trước camera máy
GATE_LOCK = os.getenv("BEBA_GATE_LOCK", "1") != "0"  # khoá MÀN HÌNH khi có người lạ / nhập sai nhiều lần mà không thấy chủ
GATE_AWAY_SECONDS = float(os.getenv("BEBA_GATE_AWAY", "90"))  # không thấy người quen quá lâu thì coi như vắng chủ
GATE_FAILS_LOCK = int(os.getenv("BEBA_GATE_FAILS", "3"))  # số lần nhập sai mật khẩu trong 10 phút thì khoá máy
HUD_MINI_AFTER = float(os.getenv("BEBA_HUD_MINI_AFTER", "60"))  # không làm việc với Bé Ba bao lâu thì HUD thu nhỏ
HUD_HTML = Path(os.getenv("BEBA_HUD_HTML", "/etc/bebaos/jarvis-hud/index.html"))  # giao diện HUD (BebaOS)
