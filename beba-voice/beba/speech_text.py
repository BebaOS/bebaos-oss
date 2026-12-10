"""Chuẩn bị văn bản để đọc: tách câu, tách đoạn Việt / Anh, chuẩn hoá tiếng Việt. Không phụ thuộc thư viện ngoài."""
import re

from .text import VI_CHARS, fold, nfc

# Viết tắt tiếng Việt hay gặp mà bộ chuẩn hoá chưa biết (bộ chuẩn hoá sẽ đánh vần từng chữ nếu không có ở đây)
VI_ABBR = {
    "TP.HCM": "thành phố Hồ Chí Minh", "TPHCM": "thành phố Hồ Chí Minh", "HCM": "Hồ Chí Minh", "VN": "Việt Nam",
    "BLLĐ": "Bộ luật Lao động", "BLDS": "Bộ luật Dân sự", "UBND": "Ủy ban nhân dân", "HĐND": "Hội đồng nhân dân",
    "CCCD": "căn cước công dân", "CMND": "chứng minh nhân dân", "BHXH": "bảo hiểm xã hội", "BHYT": "bảo hiểm y tế",
    "THPT": "trung học phổ thông", "THCS": "trung học cơ sở", "ĐH": "đại học", "SĐT": "số điện thoại",
    "GTGT": "giá trị gia tăng", "CSGT": "cảnh sát giao thông", "TNHH": "trách nhiệm hữu hạn", "HTX": "hợp tác xã",
    "BTC": "ban tổ chức", "GĐ": "giám đốc", "PGĐ": "phó giám đốc", "VNĐ": "việt nam đồng",
}
SOUTHERN = [(r"\bnghìn\b", "ngàn"), (r"\bvâng\b", "dạ")]

_ONSET = "(ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnpqrstvx])?"
_SYLLABLE = re.compile(f"^{_ONSET}[aeiouy]{{1,3}}(ch|ng|nh|[cmnpt])?$")
_WORD = re.compile(r"\w+", re.UNICODE)
# Từ tiếng Anh ngắn trông giống âm tiết Việt không dấu: đứng cạnh từ tiếng Anh thì theo tiếng Anh
# Chữ in hoa nhưng là viết tắt tiếng Việt: đọc bằng giọng Việt
VI_CAPS = {"TP", "HN", "VND", "Q", "P", "KCN", "CTY", "MKT"}
EN_LEAN = {"to", "you", "the", "is", "it", "in", "on", "at", "of", "or", "a", "an", "i", "am", "me", "my", "we",
           "he", "she", "be", "do", "go", "so", "no", "up", "by", "as", "if", "my", "our", "can", "get", "set", "top"}


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?…])\s+|\n+", nfc(text).strip())
    return [p.strip() for p in parts if p.strip()]


def expand_abbr(text: str) -> str:
    for k, v in VI_ABBR.items():
        text = re.sub(rf"(?<!\w){k}(?!\w)", v, text)
    return text


def _kind(tok: str) -> str:
    """'vi' chắc chắn Việt, 'en' chắc chắn Anh, '?' chưa rõ (số, từ không dấu hợp lệ cả hai thứ tiếng)."""
    words = _WORD.findall(tok)
    if not words:
        return "?"
    w = words[0]
    if any(c in VI_CHARS for c in w.lower()) or "Đ" in w:
        return "vi"
    if w.isdigit():
        return "?"
    core = tok.strip(",.!?:;()\"'")
    if "." in core or w in VI_CAPS:
        return "vi"  # TP.HCM, Q.1, P.5, v.v.
    if len(w) >= 2 and w.isupper() and w.isalpha():
        return "en"  # viết tắt tiếng Anh: AI, API, USB, HDMI (viết tắt tiếng Việt đã được mở rộng trước)
    if not _SYLLABLE.match(fold(w)):
        return "en"
    return "?e" if w.lower() in EN_LEAN else "?"


def split_lang(text: str, default: str = "vi") -> list[tuple[str, str]]:
    """Chia câu thành các đoạn liền nhau theo ngôn ngữ để đọc bằng đúng giọng."""
    toks = text.split()
    if not toks:
        return []
    kinds = [_kind(t) for t in toks]
    known = [i for i, k in enumerate(kinds) if k in ("vi", "en")]
    if not known:
        return [(default, text.strip())]
    no_vi = all(kinds[j] == "en" for j in known)
    for i, k in enumerate(kinds):
        if k.startswith("?"):
            left = next((kinds[j] for j in reversed(known) if j < i), None)
            right = next((kinds[j] for j in known if j > i), None)
            if no_vi:
                kinds[i] = "en"
            elif k == "?e":
                kinds[i] = "en" if "en" in (left, right) else "vi"
            else:
                kinds[i] = "en" if left == right == "en" else "vi"
    out: list[tuple[str, str]] = []
    for tok, k in zip(toks, kinds):
        if out and out[-1][0] == k:
            out[-1] = (k, out[-1][1] + " " + tok)
        else:
            out.append((k, tok))
    return out


def southern(text: str) -> str:
    for pat, rep in SOUTHERN:
        text = re.sub(pat, rep, text)
    return text
