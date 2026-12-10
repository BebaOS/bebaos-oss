"""
Skill Framework for Be Ba AI.
Every skill declares its required ActionTier so PolicyEngine gates all executions.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from beba_ai.security.policy_engine import ActionTier


@dataclass(frozen=True)
class SkillResult:
    success: bool
    output: str
    data: Optional[Dict[str, Any]] = None


class BaseSkill(ABC):
    name: str
    description: str
    tier: ActionTier = ActionTier.READONLY

    @abstractmethod
    def execute(self, **kwargs: Any) -> SkillResult:
        """Run the skill with validated keyword arguments."""


class SkillRegistry:
    """Central registry for Be Ba skills."""

    def __init__(self) -> None:
        self._skills: Dict[str, BaseSkill] = {}

    def register(self, skill: BaseSkill) -> None:
        self._skills[skill.name] = skill

    def get(self, name: str) -> Optional[BaseSkill]:
        return self._skills.get(name)

    def list_skills(self) -> List[Dict[str, str]]:
        return [
            {"name": s.name, "description": s.description, "tier": s.tier.value}
            for s in self._skills.values()
        ]

    def run(self, name: str, **kwargs: Any) -> SkillResult:
        skill = self.get(name)
        if skill is None:
            return SkillResult(False, f"Unknown skill: {name}")
        return skill.execute(**kwargs)
