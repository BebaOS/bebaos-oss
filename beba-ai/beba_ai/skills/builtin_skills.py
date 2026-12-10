"""Built-in core skills for BebaOS (Diagnostics, Multi-Port I/O, Network Defense, Learning)."""

from __future__ import annotations

import json
from typing import Any

import psutil

from beba_ai.io.port_manager import PortManager
from beba_ai.memory.learning_engine import ContinuousLearningEngine
from beba_ai.security.firewall_bridge import NftablesBridge
from beba_ai.security.policy_engine import ActionTier
from beba_ai.skills.base import BaseSkill, SkillResult


class SystemDiagnosticsSkill(BaseSkill):
    name = "system_diagnostics"
    description = "Inspect CPU, RAM, Disk, and Multi-Port I/O status."
    tier = ActionTier.READONLY

    def __init__(self, port_manager: PortManager) -> None:
        self.port_manager = port_manager

    def execute(self, **kwargs: Any) -> SkillResult:
        cpu = psutil.cpu_percent(interval=0.1)
        mem = psutil.virtual_memory().percent
        disk = psutil.disk_usage("/").percent
        ports = self.port_manager.scan_ports().counts()
        summary = f"CPU: {cpu:.1f}% | RAM: {mem:.1f}% | Disk: {disk:.1f}% | Ports: {ports}"
        return SkillResult(
            True,
            summary,
            {"cpu": cpu, "ram": mem, "disk": disk, "ports": ports},
        )


class NetworkBlockSkill(BaseSkill):
    name = "block_ip"
    description = "Dynamically block a malicious IPv4/IPv6 address via nftables."
    tier = ActionTier.NETWORK_BLOCK

    def __init__(self, firewall: NftablesBridge) -> None:
        self.firewall = firewall

    def execute(self, **kwargs: Any) -> SkillResult:
        ip = str(kwargs.get("ip", "")).strip()
        timeout = str(kwargs.get("timeout", "1h")).strip()
        res = self.firewall.block_ip(ip, timeout=timeout)
        return SkillResult(res.success, f"{res.message_key}: {res.ip}", {"ip": res.ip})


class LearningReportSkill(BaseSkill):
    name = "learning_report"
    description = "Summarize continuously learned knowledge and system baselines."
    tier = ActionTier.READONLY

    def __init__(self, learner: ContinuousLearningEngine) -> None:
        self.learner = learner

    def execute(self, **kwargs: Any) -> SkillResult:
        items = self.learner.summary(limit=5)
        return SkillResult(True, json.dumps(items, ensure_ascii=False), {"learned": items})
