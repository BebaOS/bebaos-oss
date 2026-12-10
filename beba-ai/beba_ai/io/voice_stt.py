"""
Offline Speech-to-Text (STT) Adapter using faster-whisper.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

log = logging.getLogger("beba.stt")


@dataclass(frozen=True)
class STTResult:
    success: bool
    text: str
    language: str
    engine: str


class FasterWhisperSTT:
    """Offline STT engine with lazy model loading and clean fallback."""

    def __init__(self, model_size: str = "base", compute_type: str = "int8") -> None:
        self.model_size = model_size
        self.compute_type = compute_type
        self._model = None

    def _ensure_model(self) -> bool:
        if self._model is not None:
            return True
        try:
            from faster_whisper import WhisperModel  # type: ignore

            self._model = WhisperModel(self.model_size, device="cpu", compute_type=self.compute_type)
            return True
        except Exception as exc:
            log.debug("faster-whisper unavailable (%s); using WebSpeech/CLI fallback.", exc)
            return False

    def transcribe(self, audio_path: Path, locale: str = "en_US") -> STTResult:
        lang = locale.split("_")[0].lower()
        if not audio_path.exists():
            return STTResult(False, "", lang, "missing-audio")
        if not self._ensure_model() or self._model is None:
            return STTResult(False, "", lang, "faster-whisper-unavailable")
        try:
            segments, _ = self._model.transcribe(str(audio_path), language=lang)
            text = " ".join(seg.text.strip() for seg in segments).strip()
            return STTResult(True, text, lang, "faster-whisper")
        except Exception as exc:
            return STTResult(False, str(exc), lang, "faster-whisper-error")
