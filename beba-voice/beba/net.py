"""Gọi HTTP tới các dịch vụ chạy trên máy (d-a-t-n, Omni MKT Studio) và tự bật dịch vụ khi cần."""
import base64
import json
import subprocess
import time
import urllib.request
import uuid

from . import config


def auth_header(auth: tuple | None) -> dict:
    return {"Authorization": "Basic " + base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode()} if auth and auth[1] else {}


def request(url: str, method: str = "GET", data: bytes | None = None, headers: dict | None = None,
            auth: tuple | None = None, timeout: float = 30):
    h = {**(headers or {}), **auth_header(auth)}
    req = urllib.request.Request(url, data, h, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


def post_json(url: str, obj: dict, **kw):
    return request(url, "POST", json.dumps(obj).encode(), {"Content-Type": "application/json"}, **kw)


def post_multipart(url: str, fields: dict, files: list[tuple[str, str, bytes, str]] = (), **kw):
    """files: [(tên trường, tên file, nội dung, content-type)]"""
    b = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for field, fname, content, ctype in files:
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{field}"; filename="{fname}"\r\n'
                     f'Content-Type: {ctype}\r\n\r\n'.encode() + content + b"\r\n")
    parts.append(f"--{b}--\r\n".encode())
    return request(url, "POST", b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={b}"}, **kw)


class Service:
    """Một dịch vụ cục bộ. Nếu chưa chạy và có lệnh "start" trong secrets.json thì tự bật, chờ tối đa 90 giây."""

    def __init__(self, name: str, cfg: dict, health: str):
        self.name, self.url, self.health = name, cfg["url"].rstrip("/"), health
        self.auth = (cfg.get("user", "admin"), cfg.get("password", ""))
        self.start_cmd, self.cwd = cfg.get("start"), cfg.get("cwd")
        self.proc = None

    def up(self) -> bool:
        try:
            request(self.url + self.health, auth=self.auth, timeout=3)
            return True
        except Exception:
            return False

    def ensure(self):
        if self.up():
            return
        if not self.start_cmd:
            raise RuntimeError(f"dịch vụ {self.name} chưa chạy ở {self.url}")
        log = (config.ROOT / "logs")
        log.mkdir(exist_ok=True)
        self.proc = subprocess.Popen(self.start_cmd, cwd=self.cwd, stdout=open(log / f"{self.name}.log", "a"),
                                     stderr=subprocess.STDOUT, shell=isinstance(self.start_cmd, str))
        for _ in range(90):
            time.sleep(1)
            if self.up():
                return
        raise RuntimeError(f"bật {self.name} quá 90 giây chưa xong, xem logs/{self.name}.log")

    def get(self, path: str, **kw):
        self.ensure()
        return request(self.url + path, auth=self.auth, **kw)

    def post_json(self, path: str, obj: dict, **kw):
        self.ensure()
        return post_json(self.url + path, obj, auth=self.auth, **kw)

    def post_multipart(self, path: str, fields: dict, files=(), **kw):
        self.ensure()
        return post_multipart(self.url + path, fields, files, auth=self.auth, **kw)
