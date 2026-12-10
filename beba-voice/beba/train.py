"""Xuất dữ liệu hội thoại thành JSONL (định dạng chat) để fine-tune LoRA trên Colab (training/colab)."""
import json
import re
from pathlib import Path

LINE = re.compile(r"^- \*\*(.+?)\*\* \(\d\d:\d\d\): (.*)$")


def pairs_from_session(text: str, user: str = "anh", bot: str = "Bé Ba") -> list[dict]:
    rows, last_user = [], None
    for line in text.splitlines():
        m = LINE.match(line)
        if not m:
            continue
        role, msg = m.groups()
        if role == user:
            last_user = msg
        elif role == bot and last_user:
            rows.append({"messages": [{"role": "user", "content": last_user}, {"role": "assistant", "content": msg}]})
            last_user = None
    return rows


# Lý do bỏ một cặp hỏi đáp, để anh xem lại trong training/xem_lai.md
BAD_REPLY = ("em gặp lỗi", "em chưa chắc", "em không chắc", "không biết", "chưa được kết nối")


def why_bad(q: str, a: str) -> str | None:
    """Trả về lý do bỏ cặp hỏi đáp (câu nghe bịa, chữ Hán, trả lời lỗi / chưa chắc...), hoặc None nếu dùng được."""
    from .ears import clean_transcript
    from .text import CJK, fold
    if q.startswith("("):
        return "cử chỉ, không phải lời nói"
    if clean_transcript(q) is None:
        return "câu nghe bịa / tiếng ồn"
    if CJK.search(q) or CJK.search(a):
        return "lẫn chữ Hán"
    if any(fold(b) in fold(a).lower() for b in BAD_REPLY):
        return "trả lời lỗi / chưa chắc"
    from .agent import TIMELY, qkey
    if any(f" {w} " in f" {qkey(q)} " for w in TIMELY):
        return "hỏi theo thời điểm (đáp án đổi theo ngày giờ)"
    if len(q.split()) < 2 or len(a.split()) < 3:
        return "quá ngắn"
    if re.search(r"\b(tôi|bạn)\b", a.lower()):
        return "sai xưng hô (phải là em / anh)"
    return None


SEED = Path(__file__).resolve().parent.parent / "tools" / "colab" / "du_lieu_mau.jsonl"


def export_dataset(vault: Path, out: Path, seed: Path | None = SEED) -> int:
    """Xuất cặp hỏi đáp tốt ra train.jsonl / valid.jsonl, kèm training/xem_lai.md để anh kiểm tra trước khi train."""
    from .agent import SYSTEM
    vault = Path(vault)
    pairs = [(r["messages"][0]["content"], r["messages"][1]["content"], p.stem)
             for p in sorted((vault / "sessions").glob("*.md"))
             for r in pairs_from_session(p.read_text(encoding="utf-8"))]
    answers = vault / "answers.json"  # câu trả lời Bé Ba đã nhớ (đã qua lọc chưa chắc)
    if answers.exists():
        pairs += [(q, a, "answers.json") for q, a in json.loads(answers.read_text(encoding="utf-8")).items()]
    from .agent import qkey
    act = vault / "hoat_dong.jsonl"  # anh bấm "Sai" trên bảng nổi
    wrong = {qkey(r["nghe"]) for r in map(json.loads, act.read_text(encoding="utf-8").splitlines() if act.exists() else [])
             if r.get("sai")}
    kept, dropped, seen = [], [], set()
    if seed and seed.exists():  # bộ mẫu soạn tay: đã chuẩn, không qua bộ lọc (có cả câu "em chưa chắc" đúng lúc)
        for line in seed.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            seen.add(r["q"].lower().strip())
            kept.append((r["q"], r["a"], "du_lieu_mau"))
    from .agent import drop_offers
    for q, a, src in pairs:
        a = drop_offers(a)  # bỏ câu "cần em giúp gì nữa không" khỏi câu trả lời mẫu
        reason = ("anh đánh dấu sai" if qkey(q) in wrong else None) or why_bad(q, a) or \
            ("trùng" if q.lower().strip() in seen else None)
        if reason:
            dropped.append((reason, q, a, src))
            continue
        seen.add(q.lower().strip())
        kept.append((q, a, src))
    rows = [{"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q},
                          {"role": "assistant", "content": a}]} for q, a, _ in kept]
    out.parent.mkdir(parents=True, exist_ok=True)
    cut = len(rows) - max(1, len(rows) // 10) if len(rows) >= 10 else len(rows)  # 10% cuối làm valid
    dump = lambda rs: "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rs)
    out.write_text(dump(rows[:cut]), encoding="utf-8")
    (out.parent / "valid.jsonl").write_text(dump(rows[cut:]), encoding="utf-8")
    lines = [f"# Dữ liệu train: giữ {len(kept)}, bỏ {len(dropped)}", "",
             "Nên có ít nhất vài trăm cặp tốt mới đáng train. Thấy cặp nào sai thì xoá trong vault/sessions hoặc báo em.", "",
             "## Giữ lại", ""] + [f"- **{q}** -> {a} ({src})" for q, a, src in kept] + ["", "## Bỏ", ""] + \
        [f"- [{r}] **{q}** -> {a} ({src})" for r, q, a, src in dropped]
    (out.parent / "xem_lai.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(rows)
