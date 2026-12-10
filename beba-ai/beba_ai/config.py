"""
Externalized Configuration Loader for BebaOS (No Hardcoding).
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional, Tuple


def _find_config_file(filename: str) -> Optional[Path]:
    env_dir = os.environ.get("BEBA_CONFIG_DIR")
    candidates = [
        Path(env_dir) / filename if env_dir else None,
        Path("/etc/bebaos") / filename,
        Path(__file__).resolve().parents[3] / "config" / filename,
    ]
    for path in candidates:
        if path and path.exists():
            return path
    return None


@dataclass(frozen=True)
class WatcherPattern:
    regex: str
    severity: str
    description: str


@dataclass(frozen=True)
class SecurityRulesConfig:
    safe_readonly_commands: Tuple[str, ...] = ()
    shell_metacharacters: Tuple[str, ...] = ()
    blocked_command_patterns: Tuple[str, ...] = ()
    watcher_patterns: Tuple[WatcherPattern, ...] = ()

    @classmethod
    def load(cls, path: Optional[Path] = None) -> SecurityRulesConfig:
        target = path or _find_config_file("security_rules.toml")
        if not target or not target.exists():
            return cls()
        data = tomllib.loads(target.read_text(encoding="utf-8"))
        policy = data.get("policy", {})
        watcher = data.get("watcher", {})
        patterns = tuple(
            WatcherPattern(
                regex=p["regex"],
                severity=p.get("severity", "MEDIUM"),
                description=p.get("description", "Suspicious activity"),
            )
            for p in watcher.get("patterns", [])
        )
        return cls(
            safe_readonly_commands=tuple(policy.get("safe_readonly_commands", ())),
            shell_metacharacters=tuple(policy.get("shell_metacharacters", ())),
            blocked_command_patterns=tuple(policy.get("blocked_command_patterns", ())),
            watcher_patterns=patterns,
        )


@dataclass(frozen=True)
class BebaConfig:
    os_name: str = "BebaOS"
    version: str = "0.3.0"
    language: str = "en_US"
    supported_locales: Tuple[str, ...] = ("en_US", "vi_VN")

    ollama_url: str = "http://localhost:11434/api/chat"
    model: str = "qwen2.5:7b"
    request_timeout_sec: int = 30
    context_window_messages: int = 12
    memory_db_path: Path = Path("/tmp/beba_memory.db")

    learning_enabled: bool = True
    auto_block_threshold: int = 3
    knowledge_recall_limit: int = 5
    baseline_ema_alpha: float = 0.2

    scan_interval: float = 2.0
    max_seen_pids: int = 10000
    dry_run_firewall: bool = False
    firewall_table_family: str = "inet"
    firewall_table_name: str = "beba_filter"
    firewall_set_v4: str = "beba_blocklist"
    firewall_set_v6: str = "beba_blocklist_v6"
    default_block_timeout: str = "1h"

    ipc_socket_path: Path = Path("/tmp/beba-ai.sock")
    hud_host: str = "127.0.0.1"
    hud_port: int = 8765
    bindings: Dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(
        cls,
        config_path: Optional[Path] = None,
        language_override: Optional[str] = None,
        model_override: Optional[str] = None,
    ) -> BebaConfig:
        target = config_path or _find_config_file("bebaos.toml")
        raw: Dict = tomllib.loads(target.read_text(encoding="utf-8")) if target else {}

        sys_cfg = raw.get("system", {})
        brain_cfg = raw.get("brain", {})
        learn_cfg = raw.get("learning", {})
        sec_cfg = raw.get("security", {})
        mm_cfg = raw.get("multimodal", {})

        primary_db = Path(brain_cfg.get("memory_db_path", "/var/lib/bebaos/beba_memory.db"))
        user_rel = brain_cfg.get("user_memory_relpath", ".local/share/bebaos/beba_memory.db")
        persistent_user_db = Path.home() / user_rel
        chosen_db = primary_db if os.access(primary_db.parent, os.W_OK) else persistent_user_db

        return cls(
            os_name=sys_cfg.get("os_name", "BebaOS"),
            version=sys_cfg.get("version", "0.3.0"),
            language=language_override or os.environ.get("BEBA_LANG") or sys_cfg.get("default_locale", "en_US"),
            supported_locales=tuple(sys_cfg.get("supported_locales", ("en_US", "vi_VN"))),
            ollama_url=os.environ.get("BEBA_OLLAMA_URL") or brain_cfg.get("ollama_url", "http://localhost:11434/api/chat"),
            model=model_override or os.environ.get("BEBA_MODEL") or brain_cfg.get("model", "qwen2.5:7b"),
            request_timeout_sec=int(brain_cfg.get("request_timeout_sec", 30)),
            context_window_messages=int(brain_cfg.get("context_window_messages", 12)),
            memory_db_path=chosen_db,
            learning_enabled=bool(learn_cfg.get("enabled", True)),
            auto_block_threshold=int(learn_cfg.get("auto_block_threshold", 3)),
            knowledge_recall_limit=int(learn_cfg.get("knowledge_recall_limit", 5)),
            baseline_ema_alpha=float(learn_cfg.get("baseline_ema_alpha", 0.2)),
            scan_interval=float(sec_cfg.get("scan_interval_sec", 2.0)),
            max_seen_pids=int(sec_cfg.get("max_seen_pids", 10000)),
            dry_run_firewall=(os.environ.get("BEBA_DRY_RUN_FW") == "1") or bool(sec_cfg.get("dry_run_firewall", False)),
            firewall_table_family=sec_cfg.get("firewall_table_family", "inet"),
            firewall_table_name=sec_cfg.get("firewall_table_name", "beba_filter"),
            firewall_set_v4=sec_cfg.get("firewall_set_v4", "beba_blocklist"),
            firewall_set_v6=sec_cfg.get("firewall_set_v6", "beba_blocklist_v6"),
            default_block_timeout=sec_cfg.get("default_block_timeout", "1h"),
            ipc_socket_path=Path(mm_cfg.get("ipc_socket_path", "/tmp/beba-ai.sock")),
            hud_host=mm_cfg.get("hud_host", "127.0.0.1"),
            hud_port=int(mm_cfg.get("hud_port", 8765)),
            bindings=dict(mm_cfg.get("bindings", {})),
        )
