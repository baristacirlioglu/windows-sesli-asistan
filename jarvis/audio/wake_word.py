from __future__ import annotations

import importlib.util
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

from jarvis.app.config import JarvisConfig
from jarvis.app.lifecycle import JarvisLifecycle

logger = logging.getLogger(__name__)

WakeWordCallback = Callable[["WakeWordEvent"], None]


@dataclass(frozen=True)
class WakeWordEvent:
    phrase: str
    confidence: float
    timestamp: datetime
    provider: str
    raw_payload: dict[str, Any] | None = None


class WakeWordProvider(Protocol):
    @property
    def is_running(self) -> bool:
        raise NotImplementedError

    def start(self) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def listen(self, callback: WakeWordCallback) -> None:
        raise NotImplementedError


@dataclass
class MockWakeWordProvider:
    wake_word: str = "hey jarvis"
    provider_name: str = "mock"
    _callback: WakeWordCallback | None = field(default=None, init=False, repr=False)
    _running: bool = field(default=False, init=False, repr=False)

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        self._running = True
        logger.info("mock_wake_word_provider_started", extra={"wake_word": self.wake_word})

    def stop(self) -> None:
        self._running = False
        logger.info("mock_wake_word_provider_stopped")

    def listen(self, callback: WakeWordCallback) -> None:
        self._callback = callback

    def trigger(
        self,
        phrase: str | None = None,
        confidence: float = 1.0,
        raw_payload: dict[str, Any] | None = None,
    ) -> WakeWordEvent | None:
        if not self._running:
            logger.debug("mock_wake_word_trigger_ignored_provider_not_running")
            return None

        event = WakeWordEvent(
            phrase=phrase or self.wake_word,
            confidence=confidence,
            timestamp=datetime.now(UTC),
            provider=self.provider_name,
            raw_payload=raw_payload,
        )
        logger.info(
            "mock_wake_word_triggered",
            extra={"phrase": event.phrase, "confidence": event.confidence},
        )
        if self._callback:
            self._callback(event)
        return event


class OptionalOpenWakeWordProvider:
    provider_name = "openwakeword"

    def __init__(self, wake_word: str) -> None:
        self.wake_word = wake_word
        self._callback: WakeWordCallback | None = None
        self._running = False
        self._available = importlib.util.find_spec("openwakeword") is not None

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_available(self) -> bool:
        return self._available

    def start(self) -> None:
        if not self._available:
            logger.warning(
                "openwakeword_provider_unavailable",
                extra={"reason": "openwakeword package is not installed"},
            )
            self._running = False
            return

        # TODO: Wire openWakeWord model inference and Windows microphone input.
        logger.warning("openwakeword_provider_skeleton_not_started")
        self._running = False

    def stop(self) -> None:
        self._running = False

    def listen(self, callback: WakeWordCallback) -> None:
        self._callback = callback


class WakeWordListener:
    def __init__(
        self,
        config: JarvisConfig,
        provider: WakeWordProvider | None = None,
        lifecycle: JarvisLifecycle | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self.provider = provider or create_wake_word_provider(
            config.wake_word_provider,
            config.wake_word,
        )
        self.lifecycle = lifecycle
        self.clock = clock
        self._callbacks: list[WakeWordCallback] = []
        self._last_triggered_at: float | None = None
        self._started = False

    @property
    def is_running(self) -> bool:
        return self._started and self.provider.is_running

    def add_callback(self, callback: WakeWordCallback) -> None:
        self._callbacks.append(callback)

    def listen(self, callback: WakeWordCallback) -> None:
        self.add_callback(callback)

    def start(self) -> bool:
        if self.is_running:
            logger.debug("wake_word_listener_start_ignored_already_running")
            return True

        try:
            self.provider.listen(self._handle_event)
            self.provider.start()
        except Exception:
            logger.exception("wake_word_listener_start_failed")
            self._started = False
            return False

        self._started = self.provider.is_running
        if self.lifecycle and self._started:
            self.lifecycle.start_wake_word_listening()

        if self._started:
            logger.info(
                "wake_word_listener_started",
                extra={
                    "wake_word": self.config.wake_word,
                    "provider": self.config.wake_word_provider,
                    "cooldown_seconds": self.config.wake_word_cooldown_seconds,
                    "confidence_threshold": self.config.wake_word_confidence_threshold,
                },
            )
        else:
            logger.warning(
                "wake_word_listener_provider_not_running",
                extra={"provider": self.config.wake_word_provider},
            )
        return self._started

    def stop(self) -> None:
        if not self._started and not self.provider.is_running:
            logger.debug("wake_word_listener_stop_ignored_not_running")
            return

        try:
            self.provider.stop()
        except Exception:
            logger.exception("wake_word_listener_stop_failed")
        finally:
            self._started = False
            logger.info("wake_word_listener_stopped")

    def _handle_event(self, event: WakeWordEvent) -> None:
        if not self._matches_configured_phrase(event.phrase):
            logger.debug(
                "wake_word_event_ignored_phrase_mismatch",
                extra={"phrase": event.phrase, "expected": self.config.wake_word},
            )
            return

        if event.confidence < self.config.wake_word_confidence_threshold:
            logger.info(
                "wake_word_event_ignored_low_confidence",
                extra={
                    "phrase": event.phrase,
                    "confidence": event.confidence,
                    "threshold": self.config.wake_word_confidence_threshold,
                },
            )
            return

        now = self.clock()
        if self._is_in_cooldown(now):
            logger.info(
                "wake_word_event_ignored_cooldown",
                extra={
                    "phrase": event.phrase,
                    "cooldown_seconds": self.config.wake_word_cooldown_seconds,
                },
            )
            return

        self._last_triggered_at = now
        logger.info(
            "wake_word_event_accepted",
            extra={
                "phrase": event.phrase,
                "confidence": event.confidence,
                "provider": event.provider,
            },
        )

        if self.lifecycle:
            self.lifecycle.wake_word_detected(event)

        for callback in list(self._callbacks):
            try:
                callback(event)
            except Exception:
                logger.exception("wake_word_listener_callback_failed")

    def _is_in_cooldown(self, now: float) -> bool:
        if self._last_triggered_at is None:
            return False
        elapsed = now - self._last_triggered_at
        return elapsed < self.config.wake_word_cooldown_seconds

    def _matches_configured_phrase(self, phrase: str) -> bool:
        return _normalize_phrase(phrase) == _normalize_phrase(self.config.wake_word)


def create_wake_word_provider(provider_name: str, wake_word: str) -> WakeWordProvider:
    normalized = provider_name.strip().casefold()
    if normalized in {"openwakeword", "open_wake_word"}:
        provider = OptionalOpenWakeWordProvider(wake_word)
        if provider.is_available:
            return provider

        logger.warning("wake_word_provider_falling_back_to_mock", extra={"provider": normalized})
        return MockWakeWordProvider(wake_word=wake_word)

    if normalized != "mock":
        logger.warning(
            "unknown_wake_word_provider_falling_back_to_mock", extra={"provider": normalized}
        )
    return MockWakeWordProvider(wake_word=wake_word)


def _normalize_phrase(phrase: str) -> str:
    return " ".join(phrase.strip().casefold().split())
