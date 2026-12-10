import re
import unicodedata

VI_CHARS = set("ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ")


# Chữ Hán / Nhật / Hàn và dấu câu toàn khổ: não qwen và Whisper đôi khi chen vào
CJK = re.compile(r"[\u2e80-\u303f\u3040-\u30ff\u3100-\u31ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef]+")


def cjk_ratio(s: str) -> float:
    letters = [c for c in s if c.isalpha()]
    return sum(1 for c in letters if CJK.match(c)) / len(letters) if letters else 0.0


def strip_cjk(s: str) -> str:
    return re.sub(r"\s+([,.!?])", r"\1", re.sub(r"[ \t]{2,}", " ", CJK.sub(" ", s))).strip()


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def _fold1(c: str) -> str:
    base = unicodedata.normalize("NFD", c.lower())[:1] or c
    return "d" if base == "đ" else base


def fold(s: str) -> str:
    """Chữ thường, bỏ dấu, giữ nguyên độ dài để vị trí khớp với chuỗi gốc (NFC)."""
    return "".join(_fold1(c) for c in nfc(s))


def detect_lang(s: str) -> str:
    return "vi" if any(c in VI_CHARS for c in nfc(s).lower()) else "en"


def tokens(s: str) -> list[str]:
    return re.findall(r"\w+", fold(s))


def slug(s: str, n: int = 50) -> str:
    return re.sub(r"[^a-z0-9]+", "-", fold(s)).strip("-")[:n] or "ghi-chu"
