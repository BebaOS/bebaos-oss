"""
Continuous Self-Learning Engine for Be Ba AI.
Learns system telemetry baselines (EMA), threat frequencies, and user knowledge continuously.
"""

from __future__ import annotations

from typing import Dict, List

from beba_ai.memory.store import MemoryStore


class ContinuousLearningEngine:
    """Adaptive learning loop backed by MemoryStore."""

    def __init__(
        self,
        memory: MemoryStore,
        ema_alpha: float = 0.2,
        auto_block_threshold: int = 3,
    ) -> None:
        self.memory = memory
        self.ema_alpha = ema_alpha
        self.auto_block_threshold = auto_block_threshold
        self._threat_counts: Dict[str, int] = {}

    def observe_telemetry(self, cpu: float, ram: float) -> Dict[str, float]:
        prev_cpu_raw = self.memory.get_fact("baseline_cpu_ema")
        prev_ram_raw = self.memory.get_fact("baseline_ram_ema")
        prev_cpu = float(prev_cpu_raw) if prev_cpu_raw is not None else cpu
        prev_ram = float(prev_ram_raw) if prev_ram_raw is not None else ram

        new_cpu = self.ema_alpha * cpu + (1.0 - self.ema_alpha) * prev_cpu
        new_ram = self.ema_alpha * ram + (1.0 - self.ema_alpha) * prev_ram

        self.memory.remember_fact("baseline_cpu_ema", f"{new_cpu:.2f}")
        self.memory.remember_fact("baseline_ram_ema", f"{new_ram:.2f}")
        return {"cpu_ema": round(new_cpu, 2), "ram_ema": round(new_ram, 2)}

    def learn_from_threat(self, signature: str, severity: str) -> bool:
        """Record recurring threat signature; returns True if auto-defense threshold reached."""
        count = self._threat_counts.get(signature, 0) + 1
        self._threat_counts[signature] = count
        self.memory.upsert_knowledge(
            topic=f"threat:{signature[:48]}",
            insight=f"Observed {count}x ({severity})",
            confidence=0.9 if severity == "HIGH" else 0.7,
        )
        return count >= self.auto_block_threshold

    def learn_from_interaction(self, topic: str, insight: str) -> None:
        if topic.strip() and insight.strip():
            self.memory.upsert_knowledge(topic=topic.strip()[:80], insight=insight.strip()[:300])

    def summary(self, limit: int = 5) -> List[Dict]:
        return self.memory.recall_knowledge(limit=limit)
