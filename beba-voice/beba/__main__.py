import argparse
import os
import sys
import time
import urllib.request

from . import config, snapshot
from .agent import BeBa
from .brain import Brain
from .commands import find_wake, parse_command
from .memory import Memory


def _check_brain():
    if config.LLM_BACKEND != "ollama":
        return
    try:
        urllib.request.urlopen(f"{config.OLLAMA_URL}/api/tags", timeout=3)
    except Exception:
        sys.exit("Chưa kết nối được Ollama. Chạy: brew install ollama && ollama serve, "
                 f"rồi: ollama pull {config.LLM_MODEL}")


def _integrations(sec: dict) -> dict:
    out = {}
    if "datn" in sec:
        from .datn import Datn
        out["datn"] = Datn(sec["datn"])
    if "omni_mkt" in sec:
        from .mkt import Mkt
        out["mkt"] = Mkt(sec["omni_mkt"])
    return out


def _mkt_watch(mkt, bus, every: float = 120):
    """Theo dõi phòng MKT: nghe luồng sự kiện trực tiếp của Omni nên đơn chuyển sang chờ duyệt / xong / lỗi là báo
    ngay. Omni tắt hay mất luồng thì 2 phút thử lại, nối lại thì báo cả đơn đổi trong lúc mất. Không tự bật Omni."""
    from .mkt import changes
    old = None
    while True:
        try:
            if mkt.svc.up():
                jobs = mkt.jobs()
                for j in changes(old, jobs) if old is not None else []:
                    bus.put(("mkt", "omni", j))
                old = {j.get("id"): j.get("status") for j in jobs}
                for j in mkt.events():
                    for c in changes(old, [j]):
                        bus.put(("mkt", "omni", c))
                    old[j.get("id")] = j.get("status")
        except Exception as e:
            print(f"[MKT] {e}")
        time.sleep(every)


def _morning(agent, mkt, bus, hour: int):
    """Báo cáo sáng mỗi ngày một lần (xem mkt.morning_due): giờ, thời tiết, lịch, nhắc việc, phòng MKT."""
    from .mkt import morning_due
    done = ""
    while True:
        now = time.localtime()
        if morning_due(now, hour, done):
            done = time.strftime("%Y-%m-%d", now)
            try:
                bus.put(("sang", "may", agent.morning_brief(mkt)))
            except Exception as e:
                print(f"[báo cáo sáng] lỗi: {e}")
        time.sleep(60)


def _reminders(reminders, bus, every: float = 15):
    """Tới giờ nhắc việc / hẹn giờ / báo thức thì báo anh (kể cả lúc Bé Ba đang chờ gọi tên)."""
    while True:
        try:
            for r in reminders.due():
                bus.put(("nhac", "may", r))
        except Exception as e:
            print(f"[nhắc việc] {e}")
        time.sleep(every)


def _hush(panel, mouth, get_eyes, hold: float = 0.6):
    """Ngắt lời: đang nói mà anh xòe tay trước camera ~0,6 giây, hoặc bấm Dừng trên bảng, thì Bé Ba im ngay.
    Dùng mắt chứ không dùng tai, vì micro nghe lẫn giọng của chính Bé Ba."""
    since = None
    while True:
        time.sleep(0.15)
        if not mouth.speaking.is_set():
            since = None
            continue
        if panel.paused.is_set():
            mouth.stop()
            continue
        eyes = get_eyes()
        h = getattr(eyes, "hand", None) if eyes is not None and not getattr(eyes, "paused", False) else None
        if h and time.time() - h[0] < 0.4 and h[2] == "xòe tay":
            since = since or time.time()
            if time.time() - since >= hold:
                mouth.stop()
                panel.add("tay", "xòe tay: Bé Ba dừng nói")
                since = None
        else:
            since = None


def _autolearn(memory, brain):
    """Luồng nền: cứ mỗi LEARN_EVERY_HOURS giờ thì học hàng đợi (câu chưa trả lời được cũng tự vào đây)."""
    from .learner import learn_queue
    while True:
        time.sleep(config.LEARN_EVERY_HOURS * 3600)
        try:
            for line in learn_queue(config.VAULT, brain, memory, config.AUTO_APPROVE):
                print(f"[tự học] {line}")
        except Exception as e:
            print(f"[tự học] lỗi: {e}")


def _on_event(agent, guard, people, ev, awake) -> bool:
    """Xử lý sự kiện từ các camera. Trả về True nếu cần đánh thức Bé Ba."""
    kind, cam, data = ev
    on_guard_cam = guard is not None and cam in guard.cams
    if kind == "hand" and data == ("wake",) and not awake:  # xòe tay giữ yên
        agent.say("Dạ.", "vi")
        return True
    if kind == "known":
        people.note(data, f"Gặp qua camera {cam}.")
        if on_guard_cam:
            guard.log(f"Nhận ra {data}", cam=cam)
        else:
            agent.present = data
    elif kind == "stranger" and on_guard_cam:
        guard.log("Người lạ", jpeg=data, cam=cam)
        agent.say(f"Dạ thưa anh, camera {cam} vừa thấy người lạ, em đã lưu ảnh lại rồi ạ.", "vi")
    elif kind == "motion" and on_guard_cam:
        guard.log(f"Có chuyển động ({data})", cam=cam)
    elif kind == "mkt":
        from .mkt import announce
        agent.say(announce(data), "vi")
    elif kind == "nhac":
        from .nhac import announce
        agent.say(announce(data), "vi")
    elif kind == "sang":
        agent.say(data, "vi")
    return False


def _gate_do(acts, agent, guard, panel):
    """Làm các việc Gate trả về: nói, báo màn hình, lưu nhật ký an ninh (kèm ảnh camera máy), khoá màn hình."""
    from . import may
    from .canhgac import notify
    for kind, text in acts:
        if kind == "say":
            agent.say(text, "vi")
        elif kind == "notify":
            notify("Bé Ba gác cổng", text)
        elif kind in ("photo", "log"):
            jpeg, who, eyes = None, "", agent.eyes
            if kind == "photo" and eyes and not getattr(eyes, "paused", False):
                try:
                    jpeg = eyes.jpeg()
                except Exception:
                    pass
                names = [n or "người lạ" for n in getattr(eyes, "last_names", [])]
                who = f" (camera thấy: {', '.join(names)})" if names else " (camera không thấy mặt ai)"
            panel.add("gác cổng", text + who)
            guard.log(text + who, jpeg=jpeg, cam="máy" if kind == "photo" else "hệ thống")
        elif kind == "lock":
            panel.add("gác cổng", f"{may.run('lock')} ({text})")


def run_voice(ears_cam: str | None = None):
    import queue
    import threading

    from . import mouth
    from .ears import Ears
    from .guard import Guard
    from .people import People
    _check_brain()
    sec = config.secrets()
    memory, brain, bus = Memory(config.VAULT, extra=sec.get("knowledge_dirs", [])), Brain(), queue.Queue()
    people = People(config.VAULT)
    tools = _integrations(sec)
    from .eyes import Eyes

    def make_eyes():
        return Eyes(bus=bus, people=people, hand_control=True)

    eyes = None
    try:
        eyes = make_eyes()
    except Exception as e:
        print(f"[mắt] Chạy không có camera máy: {e}")
    pointer = None
    try:
        from .mac import Pointer
        pointer = Pointer()
    except Exception as e:
        print(f"[tay] Không điều khiển chuột được: {e}")
    iot = None
    if ha := sec.get("home_assistant"):
        from .iot import HomeAssistant
        iot = HomeAssistant(ha["url"], ha["token"])
    guard = Guard(config.VAULT, bus, people)
    from .panel import Panel
    panel = Panel(eyes)
    panel.guard = guard
    gate = None
    if config.GATE:  # gác cổng chạy nền: đăng nhập sai, người lạ trước camera máy
        from .canhgac import Gate, LoginWatch
        gate = Gate()
        panel.gate = {"dang_nhap": LoginWatch(bus).start(), "khoa_man_hinh": config.GATE_LOCK}

    def say(text, lang=None):
        panel.add("Bé Ba", text)
        panel.set("đang nói")
        mouth.say(text, lang)

    agent = BeBa(memory, brain, eyes, say, people=people, iot=iot, guard=guard, make_eyes=make_eyes, **tools)
    agent.progress = panel.progress
    agent.speak_stream = config.LLM_BACKEND == "ollama"  # nói câu đầu ngay khi não nghĩ xong câu đó
    threading.Thread(target=_reminders, args=(agent.reminders, bus), daemon=True).start()
    threading.Thread(target=_hush, args=(panel, mouth, lambda: agent.eyes), daemon=True).start()
    threading.Thread(target=_morning, args=(agent, tools.get("mkt"), bus, config.MKT_MORNING_HOUR), daemon=True).start()
    threading.Thread(target=_autolearn, args=(memory, brain), daemon=True).start()
    if "mkt" in tools:
        threading.Thread(target=_mkt_watch, args=(tools["mkt"], bus), daemon=True).start()
    rtsp = sec.get("cameras", {}).get(ears_cam, {}).get("rtsp") if ears_cam else None
    if ears_cam and not rtsp:
        sys.exit(f"Không có camera '{ears_cam}' trong secrets.json")
    overlay = None
    try:
        panel.start()
        # bảng nổi AppKit chỉ có trên Mac; BebaOS mở HUD web ở http://127.0.0.1:<cổng> (panel phục vụ trang "/")
        if os.environ.get("BEBA_OVERLAY", "1" if sys.platform == "darwin" else "0") != "0":
            import subprocess
            overlay = subprocess.Popen([sys.executable, "-m", "beba.overlay"], env={
                **os.environ, "BEBA_PANEL_TOKEN": panel.token, "BEBA_PANEL_PORT": str(panel.port)})
    except OSError as e:
        print(f"[bảng] Không mở được bảng điều khiển: {e}")
    panel.set("đang nạp giọng nói")
    print("Đang nạp giọng nói...")
    mouth.warm_up()
    panel.set("đang hiệu chỉnh micro")
    print("Đang hiệu chỉnh micro, anh giữ yên lặng 1 giây...")
    ears = Ears(rtsp=rtsp)
    panel.threshold = ears.threshold
    agent.say("Bé Ba chào anh.", "vi")
    awake, until = False, 0.0
    active_at = 0.0  # lần cuối anh làm việc với Bé Ba: HUD toàn màn hình tới HUD_MINI_AFTER giây sau mốc này

    def ask(text, lang=None):
        nonlocal awake, until, active_at
        active_at = time.time()
        panel.set("đang nghĩ")
        agent.handle(text, lang)
        from .agent import CONFIRM_SECONDS  # đang hỏi có / không thì nghe lâu hơn để anh kịp trả lời
        wait = CONFIRM_SECONDS if agent.pending_confirm else config.FOLLOWUP_SECONDS
        awake, until = not agent.sleeping, time.time() + wait

    try:
        while not panel.quit.is_set():
            while not bus.empty():
                ev = bus.get_nowait()
                if ev[0] == "head":  # gật / lắc đầu khi Bé Ba đang hỏi có / không
                    panel.add("mắt", f"anh {ev[2]} đầu")
                    if agent.head_gesture(ev[2]) is not None:
                        awake, until = not agent.sleeping, time.time() + config.FOLLOWUP_SECONDS
                    continue
                if ev[0] == "hand" and ev[2][0] != "wake":
                    if pointer and (msg := pointer.do(ev[2])):
                        panel.add("tay", msg)
                    continue
                if ev[0] == "dangnhap":
                    if gate:
                        _gate_do(gate.login(ev[2]), agent, guard, panel)
                    continue
                if gate and ev[1] == "máy" and ev[0] == "stranger":
                    _gate_do(gate.stranger(), agent, guard, panel)
                if ev[0] in ("known", "stranger"):
                    what = {"known": "nhận ra", "stranger": "người chưa quen"}[ev[0]]
                    panel.add("mắt", f"{what} (camera {ev[1]})" + (f": {ev[2]}" if isinstance(ev[2], str) else ""))
                if _on_event(agent, guard, people, ev, awake):
                    awake, until = True, time.time() + config.FOLLOWUP_SECONDS
            if panel.wake.is_set():
                panel.wake.clear()
                panel.paused.clear()
                agent.say("Dạ.", "vi")
                awake, until, active_at = True, time.time() + 30, time.time()
            while not panel.asks.empty():
                text = panel.asks.get_nowait()
                if text == ("wrong",):  # nút "Sai" trên bảng nổi
                    panel.add("bảng", agent.mark_wrong())
                    continue
                if isinstance(text, tuple):  # nút bật / tắt mắt trên bảng nổi
                    panel.add("mắt", agent.set_eyes(text[1]))
                    continue
                print(f"Anh (gõ): {text}")
                ask(text)
            panel.awake, panel.eyes = awake, agent.eyes
            panel.auto_view(active_at)
            if gate:
                # sự kiện "known" chỉ báo 10 phút 1 lần; đọc thẳng tên camera vừa nhận ra để biết chủ còn ngồi đó
                if agent.eyes and any(getattr(agent.eyes, "last_names", [])):
                    gate.seen_known()
                panel.gate["camera"] = "đang gác" if agent.eyes and not getattr(agent.eyes, "paused", False) else "mắt đang tắt"
            if panel.paused.is_set():
                ears._drain()
                panel.level = 0.0
                time.sleep(0.3)
                continue
            panel.set("đang nghe" if awake else "chờ gọi tên")
            heard = ears.listen(max_wait=1.0)
            panel.level, panel.threshold = ears.level, ears.threshold
            if heard is None:
                if awake and time.time() > until:
                    awake = False
                continue
            text, lang = heard
            print(f"Anh: {text}")
            if not awake:
                woke, text = find_wake(text)
                # vừa nói chuyện xong (dưới 1 phút) mà anh ra lệnh rõ ràng ("tăng âm lượng") thì làm luôn, khỏi gọi tên
                if not woke and not (time.time() - until < config.COMMAND_WINDOW and parse_command(text)[0]):
                    panel.add("bỏ qua", f"{text} (chưa gọi tên Bé Ba)")
                    panel.task = {"nghe": text, "viec": "chưa gọi tên Bé Ba nên em không trả lời",
                                  "trang_thai": "chưa gọi tên", "t0": time.time()}
                    continue
                awake, active_at = True, time.time()
                if not text:
                    agent.say("Dạ.", "vi")
                    until = time.time() + config.FOLLOWUP_SECONDS
                    continue
            panel.add("anh", text)
            ask(text, lang)
        (config.ROOT / "logs").mkdir(exist_ok=True)
        (config.ROOT / "logs" / "da_tat").touch()  # forever.sh thấy file này thì không chạy lại
        print("\nAnh đã bấm Tắt Bé Ba. Đang lưu bàn giao và snapshot...")
    except KeyboardInterrupt:
        print("\nĐang lưu bàn giao và snapshot...")
    finally:
        panel.set("đang lưu bàn giao")
        agent.end_session()
        guard.stop()
        if overlay:
            overlay.terminate()
        print("Đã lưu xong, Bé Ba tắt.", flush=True)
        # shortcut: luồng micro / mediapipe / mlx đôi khi giữ tiến trình không thoát; mọi thứ đã lưu nên thoát thẳng
        os._exit(0)
        if agent.eyes:
            agent.eyes.close()


def run_text():
    _check_brain()
    sec = config.secrets()
    agent = BeBa(Memory(config.VAULT, extra=sec.get("knowledge_dirs", [])), Brain(), None,
                 lambda t, lang=None: print(f"Bé Ba: {t}"), **_integrations(sec))
    try:
        while True:
            line = input("Anh: ").strip()
            if line in ("exit", "quit", "thoát"):
                break
            if line:
                agent.handle(line)
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        agent.end_session()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="beba", description="Bé Ba - trợ lý nghe nhìn")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("run", help="chạy nghe nhìn (mặc định)").add_argument(
        "--ears", metavar="CAMERA", help="nghe qua micro của camera an ninh có tên này trong secrets.json")
    sub.add_parser("text", help="trò chuyện bằng bàn phím, không cần micro/camera")
    sub.add_parser("snapshot", help="tạo snapshot bộ nhớ")
    sub.add_parser("snapshots", help="liệt kê snapshot")
    sub.add_parser("restore", help="khôi phục snapshot").add_argument("tag")
    sub.add_parser("learn", help="tự học 1 chủ đề qua Internet").add_argument("topic", nargs="+")
    sub.add_parser("learn-queue", help="học lần lượt các chủ đề trong vault/learn_queue.md")
    sub.add_parser("pending", help="xem mục chờ duyệt")
    sub.add_parser("approve", help="duyệt mục chờ").add_argument("name", nargs="?", default="all")
    sub.add_parser("export-train", help="xuất dữ liệu hội thoại ra JSONL để fine-tune")
    sub.add_parser("bench", help="đo CPU / RAM / thời gian nghe, nghĩ, nói").add_argument("--play", action="store_true")
    sub.add_parser("monitor", help="ghi CPU / RAM trong lúc trò chuyện thật")
    a = ap.parse_args(argv)
    v = config.VAULT
    if a.cmd in (None, "run"):
        return run_voice(getattr(a, "ears", None))
    if a.cmd == "text":
        return run_text()
    if a.cmd == "snapshot":
        return print(snapshot.take(v))
    if a.cmd == "snapshots":
        return print("\n".join(snapshot.list_snaps(v)) or "Chưa có snapshot.")
    if a.cmd == "restore":
        return print(f"Đã khôi phục {a.tag}. Trạng thái trước đó lưu ở {snapshot.restore(v, a.tag)}")
    if a.cmd == "pending":
        return print("\n".join(str(p) for p in Memory(v, start_session=False).pending()) or "Không có.")
    if a.cmd == "approve":
        m = Memory(v, start_session=False)
        if not m.pending():
            return print("Không có gì chờ duyệt.")
        snapshot.take(v, "truoc-duyet")
        moved = m.approve(a.name)
        snapshot.take(v, "sau-duyet")
        return print(f"Đã duyệt {len(moved)} mục.")
    if a.cmd == "bench":
        _check_brain()
        from .bench import bench
        return bench(a.play)
    if a.cmd == "monitor":
        from .bench import monitor
        return monitor()
    if a.cmd == "export-train":
        from .train import export_dataset
        out = config.ROOT / "training" / "train.jsonl"
        return print(f"Đã xuất {export_dataset(v, out)} cặp hỏi đáp vào {out}")
    _check_brain()
    from .learner import learn
    m, b = Memory(v, start_session=False), Brain()
    if a.cmd == "learn":
        return print(learn(" ".join(a.topic), b, m))
    if a.cmd == "learn-queue":
        from .learner import learn_queue
        q = v / "learn_queue.md"
        if not q.exists():
            q.write_text("# Hàng đợi tự học\n\n- [ ] kỹ thuật RAG mới nhất 2026\n", encoding="utf-8")
        for line in learn_queue(v, b, m, config.AUTO_APPROVE):
            print(line)

if __name__ == "__main__":
    main()
