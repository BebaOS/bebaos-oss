"""
Bilingual Voice TTS Engine for Be Ba (VieNeu-TTS Integration).
Supports English (en_US) and Vietnamese (vi_VN) voice cloning from reference samples.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional

log = logging.getLogger("beba.tts")


@dataclass(frozen=True)
class VoiceProfile:
    locale: str
    voice_id: str
    ref_audio: Path


@dataclass(frozen=True)
class TTSResult:
    success: bool
    audio_path: Optional[Path]
    engine: str
    locale: str
    detail: str = ""


class VieNeuVoiceEngine:
    """Adapter for `vieneu` (VieNeu-TTS v3 Turbo, ONNX/CPU) with clean fallback."""

    def __init__(
        self,
        profiles: Optional[Dict[str, VoiceProfile]] = None,
        output_dir: Path = Path("/tmp/bebaos-tts"),
        denoise: bool = True,
    ) -> None:
        self.profiles = profiles or {}
        self.output_dir = Path(output_dir)
        self.denoise = denoise
        self._engine = None
        self._loaded_voices: set[str] = set()

    def _ensure_engine(self) -> bool:
        if self._engine is not None:
            return True
        try:
            from vieneu import Vieneu  # type: ignore

            self._engine = Vieneu()
            return True
        except Exception as exc:
            log.debug("VieNeu-TTS unavailable (%s); using text/WebSpeech fallback.", exc)
            return False

    def speak_to_file(self, text: str, locale: str = "en_US", filename: str = "reply.wav") -> TTSResult:
        profile = self.profiles.get(locale) or self.profiles.get("en_US")
        if not self._ensure_engine() or self._engine is None:
            return TTSResult(False, None, "vieneu-unavailable", locale, "Install `vieneu` for offline neural TTS")

        self.output_dir.mkdir(parents=True, exist_ok=True)
        out_path = self.output_dir / filename
        try:
            if profile and profile.ref_audio.exists():
                if profile.voice_id not in self._loaded_voices:
                    self._engine.add_voice(profile.voice_id, str(profile.ref_audio))
                    self._loaded_voices.add(profile.voice_id)
                audio = self._engine.infer(text, voice=profile.voice_id, denoise=self.denoise)
            else:
                audio = self._engine.infer(text, denoise=self.denoise)
            self._engine.save(audio, str(out_path))
            return TTSResult(True, out_path, "vieneu", locale, "ok")
        except Exception as exc:
            return TTSResult(False, None, "vieneu-error", locale, str(exc))
