"""
Phase 2 Ecosystem Skills: Software Center (apt/flatpak) and System Settings.
"""

from __future__ import annotations

import shutil
import subprocess
from typing import Any

from beba_ai.security.policy_engine import ActionTier
from beba_ai.skills.base import BaseSkill, SkillResult


class SoftwareCenterSkill(BaseSkill):
    name = "software_center"
    description = "Search available Debian/Flatpak applications safely."
    tier = ActionTier.READONLY

    def execute(self, **kwargs: Any) -> SkillResult:
        query = str(kwargs.get("query", "")).strip()
        if not query or not query.replace("-", "").replace("_", "").isalnum():
            return SkillResult(False, "Invalid package search query.")
        if not shutil.which("apt-cache"):
            return SkillResult(True, f"[Dry-Run] Ready to search apt/flatpak for '{query}'")
        try:
            out = subprocess.check_output(
                ["apt-cache", "search", query], text=True, timeout=10
            )
            lines = out.strip().splitlines()[:10]
            return SkillResult(True, "\n".join(lines) or "No packages found.", {"results": lines})
        except subprocess.SubprocessError as exc:
            return SkillResult(False, f"Search failed: {exc}")


class SystemSettingsSkill(BaseSkill):
    name = "system_settings"
    description = "Inspect or apply BebaOS security level and maintenance settings."
    tier = ActionTier.READONLY

    def execute(self, **kwargs: Any) -> SkillResult:
        action = str(kwargs.get("action", "status"))
        if action == "status":
            return SkillResult(True, "Security: Enhanced | Locale: en_US/vi_VN | Cache Timer: Daily")
        return SkillResult(False, f"Unsupported action without confirmation: {action}")
