"""Điều khiển thiết bị IoT qua Home Assistant (REST API). Khoá cửa / báo động: không điều khiển bằng giọng."""
import json
import urllib.request

from .text import tokens

ALLOWED = {"light", "switch", "fan", "media_player", "climate", "cover", "input_boolean"}
DOORS = {"door", "garage", "gate"}  # cover loại cửa ra vào, cửa cuốn, cổng: an ninh, không mở bằng giọng nói


def allowed(s: dict) -> bool:
    domain = s["entity_id"].split(".")[0]
    return domain in ALLOWED and not (domain == "cover" and s.get("attributes", {}).get("device_class") in DOORS)
ON = ("bat", "mo", "turn on", "open")
VERB_VI = {"bat": "bật", "mo": "mở", "tat": "tắt", "dong": "đóng"}


def best_entity(name: str, states: list[dict]) -> dict | None:
    q = set(tokens(name)) - {"den", "cai", "o", "giup", "em", "anh", "nha", "di", "the"}
    best, score = None, 0.0
    for s in states:
        label = s.get("attributes", {}).get("friendly_name") or s["entity_id"]
        t = set(tokens(label)) | set(tokens(s["entity_id"].replace("_", " ")))
        hit = len(q & t) / len(q) if q else 0
        if hit > score or (hit == score and best and len(t) < len(tokens(best["entity_id"]))):
            best, score = s, hit
    return best if score >= 0.5 else None


def service_for(domain: str, verb: str) -> str:
    on = verb in ON
    if domain == "cover":
        return "open_cover" if on else "close_cover"
    if domain == "media_player":
        return "media_play" if on else "media_pause"
    return "turn_on" if on else "turn_off"


class HomeAssistant:
    def __init__(self, url: str, token: str):
        self.url, self.token = url.rstrip("/"), token

    def _req(self, path: str, data: dict | None = None):
        req = urllib.request.Request(self.url + path, json.dumps(data).encode() if data is not None else None,
                                     {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read() or b"null")

    def act(self, verb: str, name: str) -> str:
        states = [s for s in self._req("/api/states") if allowed(s)]
        ent = best_entity(name, states)
        if not ent:
            return f"em không tìm thấy thiết bị \"{name}\" trong Home Assistant"
        domain = ent["entity_id"].split(".")[0]
        self._req(f"/api/services/{domain}/{service_for(domain, verb)}", {"entity_id": ent["entity_id"]})
        label = ent.get("attributes", {}).get("friendly_name", ent["entity_id"])
        return f"em đã {VERB_VI.get(verb, verb)} {label} rồi ạ"
