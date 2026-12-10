"""Bộ não: gọi LLM cục bộ (Ollama, miễn phí) hoặc Claude API. Chỉ dùng thư viện chuẩn."""
import base64
import json
import os
import urllib.request

from . import config
from .text import CJK, cjk_ratio, strip_cjk

ONLY_VI_EN = "\nTUYỆT ĐỐI chỉ viết bằng tiếng Việt (hoặc tiếng Anh nếu được hỏi bằng tiếng Anh). Không dùng chữ Hán, Nhật, Hàn."


def _post(url: str, payload: dict, headers: dict | None = None, timeout: int = 180) -> dict:
    req = urllib.request.Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def extract_json(text: str) -> dict:
    s, e = text.find("{"), text.rfind("}")
    try:
        return json.loads(text[s:e + 1]) if s >= 0 and e > s else {}
    except json.JSONDecodeError:
        return {}


class Brain:
    def __init__(self, backend: str = config.LLM_BACKEND):
        self.backend = backend

    def _ollama(self, model, system, messages, fmt=None):
        p = {"model": model, "stream": False, "messages": [{"role": "system", "content": system}, *messages]}
        if fmt:
            p["format"] = fmt
        return _post(f"{config.OLLAMA_URL}/api/chat", p)["message"]["content"]

    def _claude(self, system, messages):
        key = os.environ["ANTHROPIC_API_KEY"]
        r = _post("https://api.anthropic.com/v1/messages",
                  {"model": config.ANTHROPIC_MODEL, "max_tokens": 800, "system": system, "messages": messages},
                  {"x-api-key": key, "anthropic-version": "2023-06-01"})
        return "".join(b.get("text", "") for b in r["content"])

    def _chat_once(self, system, messages) -> str:
        if self.backend == "anthropic":
            return self._claude(system, messages).strip()
        return self._ollama(config.LLM_MODEL, system, messages).strip()

    def chat(self, system: str, messages: list[dict]) -> str:
        """Trả lời không lẫn chữ Hán: lẫn nhiều thì hỏi lại 1 lần với lời nhắc chặt hơn, sau đó luôn lọc bỏ."""
        msgs = [{**m, "content": strip_cjk(m["content"])} if isinstance(m.get("content"), str) else m for m in messages]
        reply = self._chat_once(system + ONLY_VI_EN, msgs)
        if cjk_ratio(reply) > 0.15:
            reply = self._chat_once(system + ONLY_VI_EN, msgs)
        return strip_cjk(reply) if CJK.search(reply) else reply

    def stream(self, system: str, messages: list[dict]):
        """Trả lời từng mẩu khi não đang nghĩ (để Bé Ba nói câu đầu sớm). Claude: trả cả câu một lần."""
        msgs = [{**m, "content": strip_cjk(m["content"])} if isinstance(m.get("content"), str) else m for m in messages]
        if self.backend != "ollama":
            yield self.chat(system, msgs)
            return
        p = {"model": config.LLM_MODEL, "stream": True,
             "messages": [{"role": "system", "content": system + ONLY_VI_EN}, *msgs]}
        req = urllib.request.Request(f"{config.OLLAMA_URL}/api/chat", json.dumps(p).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=180) as r:
            for line in r:
                if line.strip():
                    d = json.loads(line)
                    yield d.get("message", {}).get("content", "")
                    if d.get("done"):
                        break

    def json(self, prompt: str) -> dict:
        sys = "Bạn chỉ trả lời bằng JSON hợp lệ."
        msgs = [{"role": "user", "content": prompt}]
        if self.backend == "anthropic":
            return extract_json(self._claude(sys, msgs))
        return extract_json(self._ollama(config.LLM_MODEL, sys, msgs, fmt="json"))

    def see(self, jpeg: bytes, question: str) -> str:
        b64 = base64.b64encode(jpeg).decode()
        if self.backend == "anthropic":
            content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
                       {"type": "text", "text": question}]
            return self._claude("Mô tả ngắn gọn, đúng những gì thấy.", [{"role": "user", "content": content}]).strip()
        msgs = [{"role": "user", "content": question, "images": [b64]}]
        return self._ollama(config.VISION_MODEL, "Describe briefly and accurately.", msgs).strip()
