"""
Zero-Trust Policy Engine (MAC-style Gate, Config-Driven).
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from beba_ai.config import SecurityRulesConfig


class ActionTier(str, Enum):
    READONLY = "readonly"
    NETWORK_BLOCK = "network_block"
    SYSTEM_MUTATE = "system_mutate"
    DENIED = "denied"


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    tier: ActionTier
    reason_key: str
    pattern: str = ""


class PolicyEngine:
    """Mandatory policy gate evaluated before any OS-level action."""

    def __init__(self, rules: Optional[SecurityRulesConfig] = None) -> None:
        self.rules = rules or SecurityRulesConfig.load()

    def authorize_command(self, command: str) -> PolicyDecision:
        raw = command.strip()
        if not raw:
            return PolicyDecision(False, ActionTier.DENIED, "policy.confirm_required")

        lowered = raw.lower()
        for pattern in self.rules.blocked_command_patterns:
            if re.search(pattern, lowered):
                return PolicyDecision(False, ActionTier.DENIED, "policy.blocked", pattern=pattern)

        if any(meta in raw for meta in self.rules.shell_metacharacters):
            return PolicyDecision(False, ActionTier.SYSTEM_MUTATE, "policy.confirm_required")

        try:
            tokens = shlex.split(raw)
        except ValueError:
            return PolicyDecision(False, ActionTier.DENIED, "policy.confirm_required")

        base_cmd = tokens[0].split("/")[-1] if tokens else ""
        if base_cmd in self.rules.safe_readonly_commands:
            return PolicyDecision(True, ActionTier.READONLY, "policy.readonly")

        return PolicyDecision(False, ActionTier.SYSTEM_MUTATE, "policy.confirm_required")
