from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class RealtimeLatencySnapshot:
    session_connect_ms: int | None = None
    first_audio_frame_ms: int | None = None
    first_assistant_audio_ms: int | None = None
    interruption_cutoff_ms: int | None = None
    reconnect_ms: int | None = None
    reconnect_attempts: int = 0
    last_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class RealtimeLatencyTracer:
    def __init__(self, *, clock: Callable[[], float] | None = None) -> None:
        self.clock = clock or time.monotonic
        self._session_connect_started_at: float | None = None
        self._turn_started_at: float | None = None
        self._response_requested_at: float | None = None
        self._reconnect_started_at: float | None = None
        self._session_connect_ms: int | None = None
        self._first_audio_frame_ms: int | None = None
        self._first_assistant_audio_ms: int | None = None
        self._interruption_cutoff_ms: int | None = None
        self._reconnect_ms: int | None = None
        self._reconnect_attempts = 0
        self._last_error: str | None = None

    def snapshot(self) -> RealtimeLatencySnapshot:
        return RealtimeLatencySnapshot(
            session_connect_ms=self._session_connect_ms,
            first_audio_frame_ms=self._first_audio_frame_ms,
            first_assistant_audio_ms=self._first_assistant_audio_ms,
            interruption_cutoff_ms=self._interruption_cutoff_ms,
            reconnect_ms=self._reconnect_ms,
            reconnect_attempts=self._reconnect_attempts,
            last_error=self._last_error,
        )

    def mark_session_connect_started(self) -> None:
        self._session_connect_started_at = self.clock()

    def mark_session_connected(self) -> None:
        if self._session_connect_started_at is None:
            return
        self._session_connect_ms = _elapsed_ms(self.clock(), self._session_connect_started_at)
        self._session_connect_started_at = None
        self._last_error = None

    def mark_turn_started(self) -> None:
        self._turn_started_at = self.clock()
        self._first_audio_frame_ms = None
        self._first_assistant_audio_ms = None
        self._response_requested_at = None

    def mark_first_audio_frame_sent(self) -> None:
        if self._first_audio_frame_ms is not None:
            return
        start = self._turn_started_at
        if start is not None:
            self._first_audio_frame_ms = _elapsed_ms(self.clock(), start)

    def mark_response_requested(self) -> None:
        self._response_requested_at = self.clock()
        self._first_assistant_audio_ms = None

    def mark_first_assistant_audio(self) -> None:
        if self._first_assistant_audio_ms is not None:
            return
        start = self._response_requested_at or self._turn_started_at
        if start is not None:
            self._first_assistant_audio_ms = _elapsed_ms(self.clock(), start)

    def mark_interruption(self, *, audio_end_ms: int | None) -> None:
        self._interruption_cutoff_ms = audio_end_ms

    def mark_reconnect_started(self) -> None:
        self._reconnect_started_at = self.clock()
        self._reconnect_attempts += 1

    def mark_reconnect_finished(self) -> None:
        if self._reconnect_started_at is None:
            return
        self._reconnect_ms = _elapsed_ms(self.clock(), self._reconnect_started_at)
        self._reconnect_started_at = None
        self._last_error = None

    def mark_error(self, error: str) -> None:
        self._last_error = error


def _elapsed_ms(now: float, start: float) -> int:
    return max(0, int(round((now - start) * 1000)))
