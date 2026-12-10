"""Đo hiệu năng thật trên máy: CPU / RAM / thời gian cho từng bước nghe, nghĩ, nói.
  bench   : tự hỏi Bé Ba vài câu bằng giọng nói tổng hợp, ghi báo cáo vào logs/
  monitor : ghi CPU / RAM mỗi giây trong lúc anh nói chuyện thật với Bé Ba (Ctrl+C để dừng và tóm tắt)"""
import contextlib
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

from . import config

GB = 1024 ** 3


class Sampler(threading.Thread):
    """Lấy mẫu mỗi `every` giây: CPU cả máy, RAM đã dùng, RAM / CPU của Bé Ba và Ollama."""

    def __init__(self, every: float = 0.25, beba_pid: int | None = None):
        super().__init__(daemon=True)
        import os

        import psutil
        self.ps, self.every, self.ncpu = psutil, every, psutil.cpu_count()
        self.beba_pid = beba_pid or os.getpid()
        self.samples: list[dict] = []
        self.marks: list[tuple[str, float, float]] = []
        self._procs: dict[int, object] = {}
        self.running = True

    def _group(self, want_ollama: bool):
        out = []
        for p in self.ps.process_iter(["pid", "name", "cmdline"]):
            try:
                cmd = " ".join(p.info["cmdline"] or []) + " " + (p.info["name"] or "")
                hit = "ollama" in cmd.lower() if want_ollama else p.info["pid"] == self.beba_pid
                if hit:
                    out.append(self._procs.setdefault(p.info["pid"], p))
            except (self.ps.NoSuchProcess, self.ps.AccessDenied):
                pass
        return out

    def _usage(self, procs) -> tuple[float, float]:
        rss = cpu = 0.0
        for p in procs:
            try:
                with p.oneshot():
                    rss += p.memory_info().rss
                    cpu += p.cpu_percent(None)
            except (self.ps.NoSuchProcess, self.ps.AccessDenied):
                pass
        return rss / GB, cpu / self.ncpu

    def _swap(self) -> float:
        try:
            return self.ps.swap_memory().used / GB
        except OSError:  # một số môi trường bị chặn đọc swap
            return 0.0

    def run(self):
        self.ps.cpu_percent(None)
        while self.running:
            time.sleep(self.every)
            try:
                self._sample()
            except Exception as e:  # không để luồng đo chết giữa chừng
                print(f"[đo] {e}")

    def _sample(self):
            vm = self.ps.virtual_memory()
            b_rss, b_cpu = self._usage(self._group(False))
            o_rss, o_cpu = self._usage(self._group(True))
            self.samples.append({"t": time.time(), "cpu": self.ps.cpu_percent(None), "mem": (vm.total - vm.available) / GB,
                                 "beba_rss": b_rss, "beba_cpu": b_cpu, "ollama_rss": o_rss, "ollama_cpu": o_cpu,
                                 "swap": self._swap()})

    @contextlib.contextmanager
    def stage(self, name: str):
        t0 = time.time()
        yield
        time.sleep(self.every * 2)  # lấy thêm mẫu cuối bước
        self.marks.append((name, t0, time.time()))

    def stats(self, t0: float, t1: float) -> dict:
        s = [x for x in self.samples if t0 <= x["t"] <= t1] or self.samples[-1:]
        avg = lambda k: sum(x[k] for x in s) / len(s)
        peak = lambda k: max(x[k] for x in s)
        return {"cpu_avg": avg("cpu"), "cpu_peak": peak("cpu"), "mem_peak": peak("mem"), "beba_rss": peak("beba_rss"),
                "ollama_rss": peak("ollama_rss"), "swap": peak("swap")}


def _machine() -> str:
    import platform

    import psutil
    return (f"{platform.platform()} | {platform.processor() or platform.machine()} | {psutil.cpu_count()} lõi | "
            f"RAM {psutil.virtual_memory().total / GB:.0f}GB")


def _table(rows: list[tuple[str, float, dict]]) -> str:
    out = ["| Bước | Thời gian (s) | CPU cả máy TB / đỉnh (%) | RAM máy đã dùng đỉnh (GB) | RAM Bé Ba (GB) | RAM Ollama (GB) | Swap (GB) |",
           "|---|---|---|---|---|---|---|"]
    for name, dur, st in rows:
        out.append(f"| {name} | {dur:.1f} | {st['cpu_avg']:.0f} / {st['cpu_peak']:.0f} | {st['mem_peak']:.1f} | "
                   f"{st['beba_rss']:.2f} | {st['ollama_rss']:.2f} | {st['swap']:.1f} |")
    return "\n".join(out)


QUESTIONS = [
    "Bé Ba ơi, hôm nay anh nên làm gì để tập trung tìm việc trên Upwork?",
    "Giải thích ngắn gọn RAG là gì và vì sao nên dùng hybrid search.",
    "Nhắc anh lịch họp lúc chín giờ sáng mai với khách hàng Mozart nha.",
]


def bench(play: bool = False) -> Path:
    import numpy as np
    import soxr

    from . import mouth
    from .agent import BeBa
    from .ears import stt_options
    from .brain import Brain
    from .memory import Memory
    from .speech_text import sentences, split_lang
    s = Sampler()
    s.start()
    time.sleep(1)
    with s.stage("Máy nghỉ (chưa nạp gì)"):
        time.sleep(2)
    with s.stage("Nạp tai: Whisper"):
        import mlx_whisper
        mlx_whisper.transcribe(np.zeros(16000, np.float32), path_or_hf_repo=config.WHISPER_MODEL)
    with s.stage("Nạp miệng: VieNeu + Kokoro"):
        mouth._E.load()
    brain = Brain()
    with s.stage(f"Nạp não: Ollama {config.LLM_MODEL}"):
        brain.chat("Trả lời đúng 1 từ.", [{"role": "user", "content": "Chào"}])
    vault = Path(tempfile.mkdtemp()) / "vault"  # vault tạm: không làm bẩn trí nhớ thật của Bé Ba
    replies: list[str] = []
    agent = BeBa(Memory(vault), brain, None, lambda t, lang=None: replies.append(t))
    turns = []
    for i, q in enumerate(QUESTIONS, 1):
        audio = soxr.resample(mouth._synth("vi", q), mouth.SR, 16000).astype(np.float32)  # giả lập anh nói vào micro
        t_turn = time.time()
        with s.stage(f"Câu {i}: nghe (Whisper)"):
            heard = mlx_whisper.transcribe(audio, path_or_hf_repo=config.WHISPER_MODEL, **stt_options()).get("text", "").strip()
        with s.stage(f"Câu {i}: nghĩ (bộ nhớ + LLM)"):
            agent.handle(heard)
        reply = replies[-1]
        first = None
        with s.stage(f"Câu {i}: nói (VieNeu + Kokoro)"):
            for sent in sentences(reply):
                wav = np.concatenate([mouth._synth(lg, t) for lg, t in split_lang(sent)])
                first = first or time.time()
                if play:
                    import sounddevice as sd
                    sd.play(wav, mouth.SR)
                    sd.wait()
        turns.append((q, heard, reply, first - t_turn if first else 0, time.time() - t_turn))
    s.running = False
    rows = [(n, t1 - t0, s.stats(t0, t1)) for n, t0, t1 in s.marks]
    rep = [f"# Đo hiệu năng Bé Ba ({datetime.now():%Y-%m-%d %H:%M})", "", f"Máy: {_machine()}",
           f"Mô hình: não `{config.LLM_MODEL}`, tai `{config.WHISPER_MODEL}`, giọng VieNeu `{config.VIENEU_VOICE}` + Kokoro `{config.KOKORO_VOICE}`",
           "", "CPU là % của cả máy (100% = mọi lõi chạy hết sức). RAM Bé Ba / Ollama là bộ nhớ thật của từng tiến trình.", "",
           _table(rows), "", "## Từng lượt hỏi đáp", "",
           "| Câu | Anh hỏi (Whisper nghe được) | Bé Ba trả lời | Chờ tới khi có tiếng (s) | Tổng (s) |", "|---|---|---|---|---|"]
    for i, (q, h, r, first, total) in enumerate(turns, 1):
        rep.append(f"| {i} | {h} | {r[:160]} | {first:.1f} | {total:.1f} |")
    out = config.ROOT / "logs" / f"do_hieu_nang_{datetime.now():%Y%m%d_%H%M}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(rep) + "\n", encoding="utf-8")
    print("\n".join(rep))
    return out


def monitor(every: float = 1.0) -> Path:
    """Chạy song song với ./run.sh; tự tìm tiến trình Bé Ba (python -m beba run)."""
    import psutil
    pid = next((p.pid for p in psutil.process_iter(["cmdline"])
                if "beba" in " ".join(p.info["cmdline"] or []) and "run" in (p.info["cmdline"] or [])
                and "monitor" not in (p.info["cmdline"] or [])), None)
    if not pid:
        print("Chưa thấy Bé Ba đang chạy (./run.sh); vẫn đo cả máy và Ollama.")
    s = Sampler(every=every, beba_pid=pid or -1)
    s.start()
    t0 = time.time()
    print("Đang ghi CPU / RAM mỗi giây. Anh nói chuyện với Bé Ba, xong nhấn Ctrl+C.")
    try:
        while True:
            time.sleep(5)
            if s.samples:
                x = s.samples[-1]
                print(f"CPU {x['cpu']:5.1f}% | RAM máy {x['mem']:.1f}GB | Bé Ba {x['beba_rss']:.2f}GB | "
                      f"Ollama {x['ollama_rss']:.2f}GB | swap {x['swap']:.1f}GB")
    except KeyboardInterrupt:
        pass
    s.running = False
    st = s.stats(t0, time.time())
    out = config.ROOT / "logs" / f"theo_doi_{datetime.now():%Y%m%d_%H%M}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(f"# Theo dõi khi trò chuyện thật ({datetime.now():%Y-%m-%d %H:%M})\n\nMáy: {_machine()}\n\n"
                   + _table([("Toàn phiên trò chuyện", time.time() - t0, st)]) + "\n", encoding="utf-8")
    import csv
    with (out.with_suffix(".csv")).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(s.samples[0]))
        w.writeheader()
        w.writerows(s.samples)
    print(out.read_text(encoding="utf-8"))
    return out
