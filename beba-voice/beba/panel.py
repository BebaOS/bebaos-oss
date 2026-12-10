"""Cổng lệnh nội bộ của Bé Ba (chỉ 127.0.0.1): bảng nổi beba/overlay.py đọc trạng thái và gửi nút bấm qua đây."""
import collections
import json
import queue
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8765
ACTIONS = ("quit", "pause", "resume", "wake", "eyes_off", "eyes_on", "ask", "wrong", "view_full", "view_mini")


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        import sys
        if not isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):
            super().handle_error(request, client_address)  # trình duyệt bỏ ngang ảnh camera thì bỏ qua


def gpu_percent() -> float | None:
    """% GPU đang dùng: Mac đọc ioreg (không cần sudo), máy có card NVIDIA đọc nvidia-smi. Không đọc được thì None."""
    import re
    import shutil
    import subprocess
    try:
        if shutil.which("ioreg"):
            out = subprocess.run(["ioreg", "-r", "-d", "1", "-w", "0", "-c", "IOAccelerator"],
                                 capture_output=True, text=True, timeout=2).stdout
            m = re.search(r'"Device Utilization %"=(\d+)', out)
            return float(m.group(1)) if m else None
        if shutil.which("nvidia-smi"):
            out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=2).stdout
            return float(out.split()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        pass
    return None


class Metrics:
    """Lấy mẫu CPU, GPU, RAM, ổ đĩa mỗi giây, giữ 60 giây gần nhất để vẽ biểu đồ trên bảng nổi."""

    def __init__(self, keep: int = 60):
        self.hist = {k: collections.deque(maxlen=keep) for k in ("cpu", "gpu", "ram", "disk_io")}
        self.disk_used, self._io = 0.0, None

    def sample(self):
        import psutil
        self.hist["cpu"].append(psutil.cpu_percent(None))
        self.hist["ram"].append(psutil.virtual_memory().percent)
        g = gpu_percent()
        self.hist["gpu"].append(g if g is not None else 0.0)
        io = psutil.disk_io_counters()
        if self._io is not None and io is not None:  # MB/giây đọc + ghi ổ đĩa
            self.hist["disk_io"].append(((io.read_bytes + io.write_bytes) - (self._io.read_bytes + self._io.write_bytes)) / 2**20)
        self._io = io
        self.disk_used = psutil.disk_usage("/").percent

    def run(self):
        while True:
            try:
                self.sample()
            except Exception:
                pass
            time.sleep(1)

    def snapshot(self) -> dict:
        return {**{k: list(v) for k, v in self.hist.items()}, "disk_used": self.disk_used}


class Panel:
    def __init__(self, eyes=None, port: int = PORT):
        self.eyes, self.port, self.guard = eyes, port, None  # guard: camera an ninh đang bật (chế độ coi nhà)
        self.token = secrets.token_hex(16)  # trang web lạ không gửi lệnh được
        self.status, self.awake, self.level, self.threshold = "đang khởi động", False, 0.0, 0.0
        self.log = collections.deque(maxlen=200)
        self.paused, self.quit, self.wake = threading.Event(), threading.Event(), threading.Event()
        self.asks: queue.Queue = queue.Queue()
        self.metrics = Metrics()
        from . import config
        self.hud = config.HUD_HTML
        self.task: dict = {}  # việc đang / vừa làm: nghe gì, hiểu thành gì, trạng thái, Bé Ba trả lời gì, mất bao lâu
        self.view, self.manual_view, self.manual_at = "mini", "", 0.0  # HUD thu nhỏ / toàn màn hình
        self.gate: dict = {}  # trạng thái gác cổng để HUD hiện

    def progress(self, step: str, heard: str = "", task: str = "", reply: str = "", ms: int = 0):
        if step == "làm":
            self.task = {"nghe": heard, "viec": task, "trang_thai": "đang làm", "t0": time.time(), "buoc": []}
        elif step == "buoc":  # một bước nhỏ khi đang làm: tra bộ nhớ, tìm trên mạng, não đang nghĩ, đang nói câu nào
            self.task.setdefault("buoc", []).append(f"{time.time() - self.task.get('t0', time.time()):4.1f}s {reply}")
            self.task["buoc"] = self.task["buoc"][-6:]
        else:
            self.task.update(trang_thai=step, tra_loi=reply, ms=ms)

    def auto_view(self, active_at: float):
        """Đang làm việc với Bé Ba thì HUD toàn màn hình, rảnh quá HUD_MINI_AFTER giây thì thu nhỏ.
        Anh bấm Thu nhỏ / Phóng to sau lần nói chuyện cuối thì giữ theo ý anh tới lần gọi Bé Ba kế tiếp."""
        from . import config
        want = "full" if time.time() - active_at < config.HUD_MINI_AFTER else "mini"
        if self.manual_at > active_at:
            want = self.manual_view
        if want != self.view:
            self.view = want
            self.apply_view(want)

    @staticmethod
    def apply_view(mode: str):
        """BebaOS: lệnh beba-hud đổi cửa sổ HUD (qua wlrctl). Máy khác (Mac dùng bảng nổi AppKit) thì bỏ qua."""
        import shutil
        import subprocess
        if exe := shutil.which("beba-hud"):
            try:
                subprocess.Popen([exe, mode], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass

    def add(self, who: str, text: str):
        self.log.append({"t": time.strftime("%H:%M:%S"), "who": who, "text": text})

    def set(self, status: str):
        self.status = status

    def command(self, action: str, text: str = "") -> bool:
        if action not in ACTIONS:
            return False
        if action == "quit":
            self.quit.set()
        elif action == "pause":
            self.paused.set()
        elif action == "resume":
            self.paused.clear()
        elif action == "wake":
            self.wake.set()
        elif action == "ask" and text.strip():
            self.asks.put(text.strip()[:500])
        elif action == "wrong":
            self.asks.put(("wrong",))
        elif action in ("view_full", "view_mini"):
            self.manual_view, self.manual_at = action[5:], time.time()
        elif action in ("eyes_off", "eyes_on"):
            self.asks.put(("eyes", action == "eyes_on"))  # vòng lặp chính bật / tắt, mở camera nếu chưa mở
        self.add("bảng", {"quit": "Tắt Bé Ba", "pause": "Tạm dừng nghe", "resume": "Nghe lại",
                          "wake": "Gọi Bé Ba", "eyes_off": "Tắt mắt", "eyes_on": "Bật mắt",
                          "ask": f"Gõ: {text.strip()[:500]}", "wrong": "Việc vừa rồi sai",
                          "view_full": "Phóng to HUD", "view_mini": "Thu nhỏ HUD"}[action])
        return True

    def cameras(self) -> dict:
        cams = {"máy": self.eyes} if self.eyes else {}
        cams.update(self.guard.cams if self.guard else {})
        return cams

    def state(self) -> dict:
        try:
            import psutil
            cpu, vm = psutil.cpu_percent(None), psutil.virtual_memory()
            ram = f"{(vm.total - vm.available) / 2**30:.1f} / {vm.total / 2**30:.0f}GB"
        except Exception:
            cpu, ram = None, "?"
        eyes = self.eyes.describe_state() if self.eyes and not getattr(self.eyes, "paused", False) else "tắt"
        return {"status": "tạm dừng" if self.paused.is_set() else self.status, "awake": self.awake,
                "level": round(self.level, 4), "threshold": round(self.threshold, 4), "cpu": cpu, "ram": ram,
                "eyes": eyes, "log": list(self.log)[-60:],
                "task": {**self.task, "giay": round(time.time() - self.task["t0"], 1)} if self.task else {},
                "metrics": self.metrics.snapshot(), "view": self.view, "gate": self.gate}

    def handler(self):
        panel = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body: bytes, ctype="application/json"):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path in ("/", "/index.html") and panel.hud.exists():
                    # trang HUD cùng nguồn 127.0.0.1 nên đọc được mã lệnh; trang web lạ không đọc được (khác nguồn)
                    html = panel.hud.read_text(encoding="utf-8").replace("__BEBA_TOKEN__", panel.token)
                    return self._send(200, html.encode(), "text/html; charset=utf-8")
                if self.path == "/state":
                    return self._send(200, json.dumps(panel.state(), ensure_ascii=False).encode())
                if self.path == "/cams":
                    return self._send(200, json.dumps(list(panel.cameras()), ensure_ascii=False).encode())
                if self.path.startswith("/cam?"):
                    from urllib.parse import parse_qs, urlparse
                    name = parse_qs(urlparse(self.path).query).get("n", ["máy"])[0]
                    cam = panel.cameras().get(name)
                    if cam and not getattr(cam, "paused", False):
                        try:
                            return self._send(200, cam.preview(), "image/jpeg")
                        except Exception:
                            pass  # camera chưa có hình
                self._send(404, b"{}")

            def do_POST(self):
                if self.path != "/cmd" or self.headers.get("X-BeBa") != panel.token:
                    return self._send(403, b'{"ok":false}')
                try:
                    body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 4096)) or b"{}")
                    ok = panel.command(str(body.get("action", "")), str(body.get("text", "")))
                except ValueError:
                    ok = False
                self._send(200 if ok else 400, json.dumps({"ok": ok}).encode())
        return H

    def start(self) -> str:
        threading.Thread(target=self.metrics.run, daemon=True).start()
        srv = _Server(("127.0.0.1", self.port), self.handler())
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self.port}"
