"""Tính toán chính xác bằng SymPy, không để não 3B tính nhẩm (hay sai).

"tính 25 nhân 48", "căn bậc hai của 2", "15 phần trăm của 200", "giải phương trình x bình phương trừ 5x cộng 6 bằng 0",
"đạo hàm của x mũ 3", "tích phân của sin x", "2 mũ 10 bằng mấy".
Chỉ nhận chữ số, phép tính và vài tên hàm trong danh sách, nên câu nói không thể chạy mã tuỳ ý.
"""
import re

from .text import fold

WORDS = [  # thứ tự quan trọng: cụm dài trước
    (r"can bac hai cua", " sqrt "), (r"can bac hai", " sqrt "), (r"can bac ba cua (\S+)", r" (\1)**(1/3) "),
    (r"can cua", " sqrt "), (r"\bcan\b", " sqrt "), (r"binh phuong", "**2"), (r"lap phuong", "**3"),
    (r"(\d+(?:[.,]\d+)?)\s*phan tram cua", r"\1/100*"), (r"phan tram", "/100"),
    (r"\bcong\b", "+"), (r"\btru\b", "-"), (r"\bnhan( voi)?\b", "*"), (r"\bchia( cho)?\b", "/"),
    (r"\bmu\b", "**"), (r"\bluy thua\b", "**"), (r"\bam\b", "-"), (r"\bphay\b", "."), (r"\bbang\b", "="),
    (r"\bmo ngoac\b", "("), (r"\bdong ngoac\b", ")"), (r"\bpi\b", " pi "), (r"\bx\b", " x "),
]
FUNCS = {"sqrt", "sin", "cos", "tan", "log", "ln", "exp", "pi", "e", "abs", "x", "y", "z"}
CUE = ("tinh", "bang may", "bang bao nhieu", "la bao nhieu", "giai phuong trinh", "dao ham", "tich phan",
       "can bac", "phan tram cua", "binh phuong", "mu ")


def looks_like_math(text: str) -> bool:
    f = fold(text)
    return bool(re.search(r"\d", f)) and any(c in f for c in CUE) or f.startswith(("giai phuong trinh", "dao ham", "tich phan"))


def to_expr(text: str) -> tuple[str, str] | None:
    """Câu nói -> (loại, biểu thức SymPy). None nếu còn chữ lạ (không phải phép tính)."""
    f = fold(text).lower()
    kind = "solve" if "phuong trinh" in f or ("=" in f and "x" in f) else "diff" if "dao ham" in f else \
        "integrate" if "tich phan" in f else "eval"
    f = re.sub(r"^(hay |em |giup anh |giup em )*", "", f)
    f = re.sub(r"\b(tinh giup anh|tinh giup|tinh|giai phuong trinh|giai|phuong trinh|dao ham|tich phan|cua|ham so|"
               r"bang may|bang bao nhieu|la bao nhieu|la may|ket qua|gia tri|nha|di|a|voi)\b", " ", f)
    f = re.sub(r"(\d),(\d)", r"\1.\2", f)  # 1,5 -> 1.5
    for pat, rep in WORDS:
        f = re.sub(pat, rep, f)
    f = f.replace("^", "**").replace("x", " x ").replace(":", "/").replace("÷", "/").replace("×", "*")
    f = re.sub(r"=\s*$", "", f.strip())
    if not f or any(w not in FUNCS for w in re.findall(r"[a-z]+", f)) or re.search(r"[^0-9a-z+\-*/().=\s]", f):
        return None
    return kind, " ".join(f.split())


def _say(v) -> str:
    import sympy as sp
    if v.is_Integer:
        return f"{int(v):,}".replace(",", ".")
    if v.is_number:
        n = float(sp.N(v))
        s = f"{n:.6g}" if abs(n) < 1e15 else f"{n:.4e}"
        return s.replace(".", ",") + ("" if v.is_Float or v.is_Rational is False else "")
    t = str(v).replace("**", " mũ ").replace("*", " nhân ").replace("sqrt", "căn ").replace("(x)", " x")
    return " ".join(re.sub(r"(^|\s)-", r"\1trừ ", t).replace(" - ", " trừ ").replace(" + ", " cộng ").split())


def solve(text: str) -> str | None:
    """Trả lời bằng lời, hoặc None nếu không phải phép tính hiểu được."""
    got = to_expr(text)
    if not got:
        return None
    import sympy as sp
    from sympy.parsing.sympy_parser import (convert_xor, implicit_multiplication_application, parse_expr,
                                            standard_transformations)
    kind, expr = got
    tr = standard_transformations + (implicit_multiplication_application, convert_xor)
    ns = {"x": sp.Symbol("x"), "y": sp.Symbol("y"), "z": sp.Symbol("z"), "ln": sp.log, "e": sp.E, "pi": sp.pi}
    x = ns["x"]
    try:
        if kind == "solve" or "=" in expr:
            left, _, right = expr.partition("=")
            eq = parse_expr(left, ns, tr) - (parse_expr(right, ns, tr) if right.strip() else 0)
            roots = sp.solve(eq, x)
            if not roots:
                return "phương trình này vô nghiệm ạ"
            return "nghiệm là " + ", ".join(f"x bằng {_say(r)}" for r in roots)
        e = parse_expr(expr, ns, tr)
        if kind == "diff":
            return f"đạo hàm là {_say(sp.simplify(sp.diff(e, x)))}"
        if kind == "integrate":
            return f"nguyên hàm là {_say(sp.integrate(e, x))} cộng C"
        v = sp.nsimplify(e) if e.free_symbols else sp.simplify(e)
        if v.has(sp.zoo, sp.nan, sp.oo):
            return "phép tính này không xác định, có chia cho 0 ạ"
        exact = _say(v)
        approx = _say(sp.N(v)) if v.is_number and not v.is_Integer and not v.is_Float else ""
        return f"bằng {exact}" + (f", khoảng {approx}" if approx and approx != exact else "")
    except (sp.SympifyError, SyntaxError, TypeError, ValueError, ZeroDivisionError, NotImplementedError):
        return None
