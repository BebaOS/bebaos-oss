"""
Lightweight HTTP/JSON Server for BebaOS JARVIS-style HUD.
"""

from __future__ import annotations

import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict

from beba_ai.core.brain import BeBaBrain
from beba_ai.io.multimodal_input import InputModality

log = logging.getLogger("beba.hud")
_HUD_HTML = Path(__file__).resolve().parents[3] / "desktop-shell" / "jarvis-hud" / "index.html"
if not _HUD_HTML.exists():
    _HUD_HTML = Path("/etc/bebaos/jarvis-hud/index.html")


def run_hud_server(brain: BeBaBrain) -> None:
    class HudHandler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: Dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/api/telemetry":
                diag = brain.skills.run("system_diagnostics").data or {}
                baselines = {}
                if brain.config.learning_enabled:
                    baselines = brain.learner.observe_telemetry(
                        diag.get("cpu", 0.0), diag.get("ram", 0.0)
                    )
                self._send_json(
                    200,
                    {
                        "os": brain.config.os_name,
                        "version": brain.config.version,
                        "locale": brain.i18n.locale,
                        "diagnostics": diag,
                        "baselines": baselines,
                        "learned": brain.learner.summary(limit=4),
                        "skills": brain.skills.list_skills(),
                        "recent_alerts": brain.memory.recent_security_events(limit=5),
                    },
                )
                return

            if _HUD_HTML.exists():
                html = _HUD_HTML.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
            else:
                self._send_json(404, {"error": "HUD HTML not found"})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            data = json.loads(raw.decode("utf-8"))

            if self.path == "/api/chat":
                reply = brain.ask(str(data.get("message", "")))
                self._send_json(200, {"reply": reply, "locale": brain.i18n.locale})
            elif self.path == "/api/input":
                mod = InputModality(str(data.get("modality", "voice")))
                result = brain.handle_multimodal(
                    mod, str(data.get("trigger", "")), str(data.get("payload", ""))
                )
                self._send_json(200, {"result": result})
            elif self.path == "/api/lang":
                active = brain.set_language(str(data.get("locale", "en_US")))
                self._send_json(200, {"locale": active})
            else:
                self._send_json(404, {"error": "Not found"})

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = ThreadingHTTPServer((brain.config.hud_host, brain.config.hud_port), HudHandler)
    log.info("JARVIS HUD active at http://%s:%s", brain.config.hud_host, brain.config.hud_port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
