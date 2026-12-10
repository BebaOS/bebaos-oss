"""
Be Ba AI Brain — Config-Driven OODA Loop + Continuous Self-Learning Orchestrator.
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

import requests

_REPO_ROOT = Path(__file__).resolve().parents[3]
if (_REPO_ROOT / "i18n").exists():
    sys.path.insert(0, str(_REPO_ROOT))

from i18n.beba_i18n import Translator  # noqa: E402
from beba_ai.config import BebaConfig, SecurityRulesConfig  # noqa: E402
from beba_ai.io.multimodal_input import InputEvent, InputModality, MultimodalInputBus  # noqa: E402
from beba_ai.io.port_manager import PortManager  # noqa: E402
from beba_ai.io.voice_stt import FasterWhisperSTT  # noqa: E402
from beba_ai.io.voice_tts import VieNeuVoiceEngine, VoiceProfile  # noqa: E402
from beba_ai.memory.learning_engine import ContinuousLearningEngine  # noqa: E402
from beba_ai.memory.store import MemoryStore  # noqa: E402
from beba_ai.security.firewall_bridge import NftablesBridge  # noqa: E402
from beba_ai.security.policy_engine import PolicyEngine  # noqa: E402
from beba_ai.skills.base import SkillRegistry  # noqa: E402
from beba_ai.skills.builtin_skills import (  # noqa: E402
    LearningReportSkill,
    NetworkBlockSkill,
    SystemDiagnosticsSkill,
)
from beba_ai.skills.ecosystem_skills import SoftwareCenterSkill, SystemSettingsSkill  # noqa: E402
from beba_ai.threat_detection.anomaly_watcher import AnomalyWatcher, SecurityAlert  # noqa: E402

log = logging.getLogger("beba")


class BeBaBrain:
    def __init__(
        self,
        config: Optional[BebaConfig] = None,
        rules: Optional[SecurityRulesConfig] = None,
        memory_db: Optional[Path] = None,
    ) -> None:
        self.config = config or BebaConfig.load()
        self.rules = rules or SecurityRulesConfig.load()
        self.i18n = Translator(locale=self.config.language)
        self.memory = MemoryStore(db_path=memory_db or self.config.memory_db_path)
        self.learner = ContinuousLearningEngine(
            memory=self.memory,
            ema_alpha=self.config.baseline_ema_alpha,
            auto_block_threshold=self.config.auto_block_threshold,
        )
        self.ports = PortManager()
        self.policy = PolicyEngine(rules=self.rules)
        self.firewall = NftablesBridge(config=self.config)

        self.skills = SkillRegistry()
        self.skills.register(SystemDiagnosticsSkill(self.ports))
        self.skills.register(NetworkBlockSkill(self.firewall))
        self.skills.register(LearningReportSkill(self.learner))
        self.skills.register(SoftwareCenterSkill())
        self.skills.register(SystemSettingsSkill())

        bundled_voices = _REPO_ROOT / "assets" / "voices"
        self.tts = VieNeuVoiceEngine(profiles={
            "vi_VN": VoiceProfile("vi_VN", "beba_vi", Path("/etc/bebaos/voices/beba_vi.wav") if Path("/etc/bebaos/voices/beba_vi.wav").exists() else bundled_voices / "beba_vi.wav"),
            "en_US": VoiceProfile("en_US", "beba_en", Path("/etc/bebaos/voices/beba_en.wav") if Path("/etc/bebaos/voices/beba_en.wav").exists() else bundled_voices / "beba_en.wav"),
        })
        self.stt = FasterWhisperSTT()

        self.input_bus = MultimodalInputBus(bindings=self.config.bindings)
        self.input_bus.register_action(
            "skill:system_diagnostics",
            lambda _ev: self.skills.run("system_diagnostics").output,
        )
        self.input_bus.register_action(
            "skill:learning_report",
            lambda _ev: self.skills.run("learning_report").output,
        )

        self.watcher = AnomalyWatcher(
            on_alert=self.handle_security_alert,
            interval=self.config.scan_interval,
            max_seen_pids=self.config.max_seen_pids,
            rules=self.rules,
        )

    def set_language(self, locale: str) -> str:
        active = self.i18n.set_locale(locale)
        self.memory.remember_fact("preferred_locale", active)
        return active

    def handle_security_alert(self, alert: SecurityAlert) -> None:
        self.memory.record_security_event(
            severity=alert.severity,
            message=alert.message,
            pid=alert.pid,
            user_name=alert.user,
        )
        if self.config.learning_enabled:
            self.learner.learn_from_threat(alert.cmdline, alert.severity)
        log.warning(self.i18n.t("alert.prefix", severity=alert.severity, message=alert.message))

    def status_summary(self) -> str:
        snap = self.ports.scan_ports()
        return self.i18n.t("io.summary", **snap.counts())

    def handle_multimodal(self, modality: InputModality, trigger: str, payload: str = "") -> str:
        return self.input_bus.dispatch(InputEvent(modality=modality, trigger=trigger, payload=payload))

    def ask(self, user_input: str) -> str:
        self.memory.add_message("user", user_input, self.i18n.locale)
        learned_items = self.learner.summary(limit=self.config.knowledge_recall_limit)
        learned_ctx = "\n".join(f"- {k['topic']}: {k['insight']}" for k in learned_items)
        system_prompt = self.i18n.t("system.prompt")
        if learned_ctx:
            system_prompt = f"{system_prompt}\n\n[Learned Context]\n{learned_ctx}"

        messages: List[Dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            *self.memory.recent_messages(limit=self.config.context_window_messages),
        ]
        try:
            resp = requests.post(
                self.config.ollama_url,
                json={"model": self.config.model, "messages": messages, "stream": False},
                timeout=self.config.request_timeout_sec,
            )
            resp.raise_for_status()
            reply = resp.json()["message"]["content"]
            self.memory.add_message("assistant", reply, self.i18n.locale)
            if self.config.learning_enabled:
                self.learner.learn_from_interaction(user_input[:60], reply[:200])
            return reply
        except requests.RequestException as exc:
            return self.i18n.t("cli.offline", error=str(exc))

    def run_daemon(self) -> None:
        log.info(self.i18n.t("daemon.starting"))
        log.info(self.status_summary())
        watcher_thread = threading.Thread(target=self.watcher.run_forever, daemon=True)
        watcher_thread.start()
        try:
            while True:
                if self.config.learning_enabled:
                    diag = self.skills.run("system_diagnostics").data or {}
                    self.learner.observe_telemetry(diag.get("cpu", 0.0), diag.get("ram", 0.0))
                time.sleep(5)
        except KeyboardInterrupt:
            log.info(self.i18n.t("daemon.stopped"))

    def run_interactive(self) -> None:
        print(f"🧠 {self.i18n.t('cli.banner')}")
        print(f"🔌 {self.status_summary()}")
        while True:
            try:
                user_text = input(f"\n{self.i18n.t('cli.prompt')} > ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not user_text:
                continue
            if user_text.lower() in {"exit", "quit"}:
                break
            if user_text.startswith("/lang "):
                new_lang = self.set_language(user_text.split(maxsplit=1)[1])
                print(f"🌐 Locale -> {new_lang}")
                continue
            if user_text == "/diag":
                print(f"📊 {self.skills.run('system_diagnostics').output}")
                continue
            if user_text == "/learn":
                print(f"🧬 {self.skills.run('learning_report').output}")
                continue
            if user_text == "/skills":
                for s in self.skills.list_skills():
                    print(f"  - {s['name']} [{s['tier']}]: {s['description']}")
                continue
            if user_text.startswith("/check "):
                decision = self.policy.authorize_command(user_text[7:])
                print(f"🛡️ {decision.tier.value}: {self.i18n.t(decision.reason_key, pattern=decision.pattern)}")
                continue
            print(f"\nBe Ba > {self.ask(user_text)}")
