"""
Unified Multimodal Input Bus for BebaOS.
Routes Voice, Gesture, Keyboard, Mouse, and Touch events through externalized bindings.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Callable, Dict, Optional


class InputModality(str, Enum):
    VOICE = "voice"
    GESTURE = "gesture"
    KEYBOARD = "key"
    MOUSE = "mouse"
    TOUCH = "touch"


@dataclass(frozen=True)
class InputEvent:
    modality: InputModality
    trigger: str
    payload: str = ""

    @property
    def binding_key(self) -> str:
        return f"{self.modality.value}:{self.trigger}"


class MultimodalInputBus:
    """Dispatches multimodal OS inputs to Be Ba actions based on config bindings."""

    def __init__(self, bindings: Optional[Dict[str, str]] = None) -> None:
        self.bindings: Dict[str, str] = dict(bindings or {})
        self._handlers: Dict[str, Callable[[InputEvent], str]] = {}

    def register_action(self, action_id: str, handler: Callable[[InputEvent], str]) -> None:
        self._handlers[action_id] = handler

    def dispatch(self, event: InputEvent) -> str:
        action_id = self.bindings.get(event.binding_key)
        if not action_id:
            return f"unbound:{event.binding_key}"
        handler = self._handlers.get(action_id)
        if not handler:
            return f"queued:{action_id}"
        return handler(event)
