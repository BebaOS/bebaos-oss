"""Chế độ coi nhà: theo dõi camera an ninh wifi (EZVIZ / Hikvision qua RTSP) khi anh cho phép."""
from datetime import datetime

from . import config
from .eyes import Eyes


class Guard:
    def __init__(self, vault, bus, people):
        self.vault, self.bus, self.people = vault, bus, people
        self.cams: dict[str, Eyes] = {}

    @staticmethod
    def configured() -> dict:
        return {k: v for k, v in config.secrets().get("cameras", {}).items() if v.get("enabled") and v.get("rtsp")}

    @property
    def active(self) -> bool:
        return bool(self.cams)

    def start(self) -> str:
        cams = self.configured()
        if not cams:
            return "chưa có camera nào được bật trong secrets.json"
        errors = []
        for name, c in cams.items():
            if name not in self.cams:
                try:
                    self.cams[name] = Eyes(c["rtsp"], name=name, bus=self.bus, people=self.people, gestures=False, faces_every=10)
                except Exception as e:
                    errors.append(f"{name}: {e}")
        self.log(f"Bật coi nhà: {', '.join(self.cams) or 'không camera nào'}")
        return f"đang coi {len(self.cams)} camera" + (f"; lỗi {'; '.join(errors)}" if errors else "")

    def stop(self) -> str:
        for e in self.cams.values():
            e.close()
        self.cams.clear()
        self.log("Tắt coi nhà")
        return "đã tắt chế độ coi nhà"

    def log(self, text: str, jpeg: bytes | None = None, cam: str = ""):
        day = self.vault / "security" / f"{datetime.now():%Y-%m-%d}"
        day.mkdir(parents=True, exist_ok=True)
        line = f"- {datetime.now():%H:%M:%S} {cam}: {text}"
        if jpeg:
            img = day / f"{datetime.now():%H%M%S}_{cam}.jpg"
            img.write_bytes(jpeg)
            line += f" ![[{img.name}]]"
        with (day.parent / f"{day.name}.md").open("a", encoding="utf-8") as f:
            f.write(line + "\n")
