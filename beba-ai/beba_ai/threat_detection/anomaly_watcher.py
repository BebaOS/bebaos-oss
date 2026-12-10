"""
Config-Driven Behavioral Anomaly Watcher for BebaOS.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Callable, List, Optional, Set

import psutil

from beba_ai.config import SecurityRulesConfig


@dataclass(frozen=True)
class SecurityAlert:
    severity: str
    pid: int
    user: str
    cmdline: str
    message: str


class AnomalyWatcher:
    def __init__(
        self,
        on_alert: Callable[[SecurityAlert], None],
        interval: float = 2.0,
        max_seen_pids: int = 10000,
        rules: Optional[SecurityRulesConfig] = None,
    ) -> None:
        self.on_alert = on_alert
        self.interval = interval
        self.max_seen_pids = max_seen_pids
        self.rules = rules or SecurityRulesConfig.load()
        self.seen_pids: Set[int] = set()

    def inspect_cmdline(self, pid: int, user: str, cmdline: str) -> List[SecurityAlert]:
        alerts: List[SecurityAlert] = []
        for rule in self.rules.watcher_patterns:
            if re.search(rule.regex, cmdline):
                alerts.append(
                    SecurityAlert(
                        severity=rule.severity,
                        pid=pid,
                        user=user,
                        cmdline=cmdline[:200],
                        message=f"{rule.description} (PID={pid}, user={user})",
                    )
                )
        return alerts

    def scan_once(self) -> List[SecurityAlert]:
        emitted: List[SecurityAlert] = []
        for proc in psutil.process_iter(["pid", "cmdline", "username"]):
            try:
                pid = proc.info["pid"]
                if pid in self.seen_pids:
                    continue
                self.seen_pids.add(pid)
                cmdline = " ".join(proc.info.get("cmdline") or [])
                if not cmdline:
                    continue
                user = proc.info.get("username") or "unknown"
                for alert in self.inspect_cmdline(pid, user, cmdline):
                    emitted.append(alert)
                    self.on_alert(alert)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        if len(self.seen_pids) > self.max_seen_pids:
            self.seen_pids.clear()
        return emitted

    def run_forever(self) -> None:
        while True:
            self.scan_once()
            time.sleep(self.interval)
