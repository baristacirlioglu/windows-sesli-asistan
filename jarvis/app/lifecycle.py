from __future__ import annotations

import logging
from enum import StrEnum
from typing import Any

logger = logging.getLogger(__name__)


class JarvisState(StrEnum):
    IDLE = "idle"
    LISTENING = "listening"
    ACTIVE = "active"
    SLEEPING = "sleeping"
    SHUTTING_DOWN = "shutting_down"


class JarvisLifecycle:
    def __init__(self) -> None:
        self.state = JarvisState.IDLE

    def start_wake_word_listening(self) -> JarvisState:
        if self.state is not JarvisState.SHUTTING_DOWN:
            self._transition(JarvisState.LISTENING)
        return self.state

    def wake_word_detected(self, event: Any | None = None) -> JarvisState:
        phrase = getattr(event, "phrase", None)
        confidence = getattr(event, "confidence", None)

        if self.state is JarvisState.SHUTTING_DOWN:
            logger.info(
                "wake_word_ignored_shutting_down",
                extra={"phrase": phrase, "confidence": confidence},
            )
            return self.state

        if self.state in {JarvisState.IDLE, JarvisState.LISTENING, JarvisState.SLEEPING}:
            logger.info(
                "wake_word_detected",
                extra={"phrase": phrase, "confidence": confidence, "state": self.state},
            )
            self._transition(JarvisState.ACTIVE)
            return self.state

        logger.info(
            "wake_word_ignored_already_active",
            extra={"phrase": phrase, "confidence": confidence},
        )
        return self.state

    def on_wake_word_detected(self) -> JarvisState:
        return self.wake_word_detected()

    def handle_user_text(self, text: str) -> JarvisState:
        normalized = _normalize_turkish_command(text)
        if normalized == "uyku moduna gec":
            return self.enter_sleep_mode()
        if normalized == "kendini kapat":
            return self.shutdown()
        return self.state

    def enter_sleep_mode(self) -> JarvisState:
        if self.state is not JarvisState.SHUTTING_DOWN:
            self._transition(JarvisState.SLEEPING)
        return self.state

    def return_to_idle(self) -> JarvisState:
        if self.state is JarvisState.SLEEPING:
            self._transition(JarvisState.IDLE)
        return self.state

    def shutdown(self) -> JarvisState:
        self._transition(JarvisState.SHUTTING_DOWN)
        return self.state

    def _transition(self, new_state: JarvisState) -> None:
        logger.info(
            "lifecycle_state_changed", extra={"from_state": self.state, "to_state": new_state}
        )
        self.state = new_state


def _normalize_turkish_command(text: str) -> str:
    normalized = text.strip().casefold()
    return normalized.translate(
        str.maketrans(
            {
                "\u00e7": "c",
                "\u0131": "i",
                "\u011f": "g",
                "\u00fc": "u",
                "\u015f": "s",
                "\u00f6": "o",
            }
        )
    )
