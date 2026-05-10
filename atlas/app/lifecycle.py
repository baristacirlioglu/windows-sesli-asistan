from __future__ import annotations

import logging
from collections.abc import Callable
from enum import StrEnum
from typing import Any

logger = logging.getLogger(__name__)


class AtlasState(StrEnum):
    IDLE = "idle"
    LISTENING = "listening"
    ACTIVE = "active"
    SLEEPING = "sleeping"
    SHUTTING_DOWN = "shutting_down"


class AtlasLifecycle:
    def __init__(self) -> None:
        self.state = AtlasState.IDLE
        self._state_listeners: list[Callable[[AtlasState], None]] = []

    def add_state_listener(self, listener: Callable[[AtlasState], None]) -> None:
        if listener not in self._state_listeners:
            self._state_listeners.append(listener)

    def remove_state_listener(self, listener: Callable[[AtlasState], None]) -> None:
        if listener in self._state_listeners:
            self._state_listeners.remove(listener)

    def start_wake_word_listening(self) -> AtlasState:
        if self.state is not AtlasState.SHUTTING_DOWN:
            self._transition(AtlasState.LISTENING)
        return self.state

    def wake_word_detected(self, event: Any | None = None) -> AtlasState:
        phrase = getattr(event, "phrase", None)
        confidence = getattr(event, "confidence", None)

        if self.state is AtlasState.SHUTTING_DOWN:
            logger.info(
                "wake_word_ignored_shutting_down",
                extra={"phrase": phrase, "confidence": confidence},
            )
            return self.state

        if self.state in {AtlasState.IDLE, AtlasState.LISTENING, AtlasState.SLEEPING}:
            logger.info(
                "wake_word_detected",
                extra={"phrase": phrase, "confidence": confidence, "state": self.state},
            )
            self._transition(AtlasState.ACTIVE)
            return self.state

        logger.info(
            "wake_word_ignored_already_active",
            extra={"phrase": phrase, "confidence": confidence},
        )
        return self.state

    def start_active_session(self, *, source: str = "manual") -> AtlasState:
        if self.state is AtlasState.SHUTTING_DOWN:
            logger.info("active_session_ignored_shutting_down", extra={"source": source})
            return self.state

        if self.state in {AtlasState.IDLE, AtlasState.LISTENING, AtlasState.SLEEPING}:
            logger.info("active_session_started", extra={"source": source, "state": self.state})
            self._transition(AtlasState.ACTIVE)
            return self.state

        logger.info("active_session_ignored_already_active", extra={"source": source})
        return self.state

    def on_wake_word_detected(self) -> AtlasState:
        return self.wake_word_detected()

    def handle_user_text(self, text: str) -> AtlasState:
        normalized = normalize_turkish_command(text)
        if normalized in {"uyku moduna gec", "uykuya gec", "uyku"}:
            return self.enter_sleep_mode()
        if normalized in {"uyan", "atlas uyan", "uyandir"}:
            return self.return_to_idle()
        if normalized in {"kendini kapat", "kapat", "atlas kapat"}:
            return self.shutdown()
        return self.state

    def enter_sleep_mode(self) -> AtlasState:
        if self.state is not AtlasState.SHUTTING_DOWN:
            self._transition(AtlasState.SLEEPING)
        return self.state

    def return_to_idle(self) -> AtlasState:
        if self.state in {AtlasState.LISTENING, AtlasState.SLEEPING}:
            self._transition(AtlasState.IDLE)
        return self.state

    def finish_active_session(self, *, next_state: AtlasState = AtlasState.IDLE) -> AtlasState:
        if self.state is AtlasState.ACTIVE:
            self._transition(next_state)
        return self.state

    def shutdown(self) -> AtlasState:
        self._transition(AtlasState.SHUTTING_DOWN)
        return self.state

    def _transition(self, new_state: AtlasState) -> None:
        logger.info(
            "lifecycle_state_changed", extra={"from_state": self.state, "to_state": new_state}
        )
        self.state = new_state
        for listener in list(self._state_listeners):
            try:
                listener(self.state)
            except Exception:
                logger.exception("lifecycle_state_listener_failed")


def normalize_turkish_command(text: str) -> str:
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


def _normalize_turkish_command(text: str) -> str:
    return normalize_turkish_command(text)
