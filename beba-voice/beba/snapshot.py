"""Snapshot bộ nhớ bằng git: mỗi snapshot là 1 commit + 1 tag, khôi phục được bất kỳ lúc nào."""
import subprocess
from datetime import datetime
from pathlib import Path

_ID = ["-c", "user.name=BeBa", "-c", "user.email=beba@localhost"]


def _git(vault: Path, *args: str) -> str:
    r = subprocess.run(["git", *_ID, "-C", str(vault), *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or r.stdout.strip())
    return r.stdout.strip()


def ensure_repo(vault: Path):
    if not (Path(vault) / ".git").exists():
        _git(vault, "init", "-q")
        (Path(vault) / ".gitignore").write_text(".obsidian/workspace*\n.trash/\nsecurity/**/*.jpg\n", encoding="utf-8")


def take(vault: Path, label: str = "thu-cong") -> str:
    ensure_repo(vault)
    _git(vault, "add", "-A")
    _git(vault, "commit", "-q", "--allow-empty", "-m", f"snapshot: {label}")
    tag = f"snap-{datetime.now():%Y%m%d-%H%M%S-%f}-{label}"
    _git(vault, "tag", tag)
    return tag


def list_snaps(vault: Path) -> list[str]:
    if not (Path(vault) / ".git").exists():
        return []
    out = _git(vault, "tag", "--list", "snap-*", "--sort=creatordate")
    return out.splitlines() if out else []


def restore(vault: Path, tag: str) -> str:
    """Lưu trạng thái hiện tại thành snapshot trước, rồi đưa vault về đúng trạng thái của tag."""
    if tag not in list_snaps(vault):
        raise ValueError(f"Không có snapshot {tag}")
    before = take(vault, "truoc-khoi-phuc")
    _git(vault, "reset", "-q", "--hard", tag)
    return before
