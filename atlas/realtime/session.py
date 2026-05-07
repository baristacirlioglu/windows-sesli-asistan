from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4


class RealtimeSessionState(StrEnum):
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    CONFIGURED = "configured"
    CLOSING = "closing"
    CLOSED = "closed"
    ERROR = "error"


@dataclass
class RealtimeSession:
    model: str
    session_id: str | None = None
    local_session_id: str = field(default_factory=lambda: str(uuid4()))
    state: RealtimeSessionState = RealtimeSessionState.DISCONNECTED
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    connected_at: datetime | None = None
    configured_at: datetime | None = None
    last_event_at: datetime | None = None
    closed_at: datetime | None = None
    last_error: str | None = None

    @property
    def is_closed(self) -> bool:
        return self.state is RealtimeSessionState.CLOSED

    @property
    def is_connected(self) -> bool:
        return self.state in {RealtimeSessionState.CONNECTED, RealtimeSessionState.CONFIGURED}

    def mark_connecting(self) -> None:
        self.state = RealtimeSessionState.CONNECTING

    def mark_connected(self) -> None:
        if self.state is not RealtimeSessionState.CONFIGURED:
            self.state = RealtimeSessionState.CONNECTED
        self.connected_at = self.connected_at or datetime.now(UTC)
        self.closed_at = None
        self.last_error = None

    def mark_configured(self) -> None:
        self.state = RealtimeSessionState.CONFIGURED
        self.configured_at = self.configured_at or datetime.now(UTC)
        self.last_error = None

    def mark_event_received(self) -> None:
        self.last_event_at = datetime.now(UTC)

    def apply_server_session(self, session_payload: dict[str, Any] | None) -> None:
        if not session_payload:
            return
        session_id = session_payload.get("id")
        if isinstance(session_id, str) and session_id.strip():
            self.session_id = session_id

    def mark_closing(self) -> None:
        if self.state is not RealtimeSessionState.CLOSED:
            self.state = RealtimeSessionState.CLOSING

    def mark_closed(self) -> None:
        self.state = RealtimeSessionState.CLOSED
        self.closed_at = datetime.now(UTC)

    def mark_error(self, error: str) -> None:
        self.state = RealtimeSessionState.ERROR
        self.last_error = error
        self.last_event_at = datetime.now(UTC)


def build_session_update_event(
    *,
    instructions: str,
    tools: list[dict[str, Any]] | None = None,
    model: str | None = None,
    output_modalities: list[str] | None = None,
    tool_choice: str = "auto",
    voice: str = "marin",
    audio_sample_rate: int = 24000,
    turn_detection: str = "server_vad",
    vad_threshold: float = 0.5,
    vad_prefix_padding_ms: int = 150,
    vad_silence_duration_ms: int = 300,
    semantic_vad_eagerness: str = "high",
    input_transcription: dict[str, Any] | None = None,
) -> dict[str, Any]:
    audio_input: dict[str, Any] = {
        "format": {
            "type": "audio/pcm",
            "rate": audio_sample_rate,
        },
        "turn_detection": _build_turn_detection(
            turn_detection=turn_detection,
            vad_threshold=vad_threshold,
            vad_prefix_padding_ms=vad_prefix_padding_ms,
            vad_silence_duration_ms=vad_silence_duration_ms,
            semantic_vad_eagerness=semantic_vad_eagerness,
        ),
    }
    if input_transcription:
        audio_input["transcription"] = input_transcription

    session: dict[str, Any] = {
        "type": "realtime",
        "model": model,
        "instructions": instructions,
        "output_modalities": output_modalities or ["audio"],
        "tool_choice": tool_choice,
        "audio": {
            "input": audio_input,
            "output": {
                "format": {
                    "type": "audio/pcm",
                    "rate": audio_sample_rate,
                },
                "voice": voice,
            },
        },
    }
    if not model:
        session.pop("model")
    if tools is not None:
        session["tools"] = tools

    return {
        "type": "session.update",
        "session": session,
    }


def _build_turn_detection(
    *,
    turn_detection: str,
    vad_threshold: float,
    vad_prefix_padding_ms: int,
    vad_silence_duration_ms: int,
    semantic_vad_eagerness: str,
) -> dict[str, Any] | None:
    normalized = turn_detection.strip().casefold()
    if normalized in {"", "none", "off", "disabled", "manual"}:
        return None

    if normalized == "semantic_vad":
        return {
            "type": "semantic_vad",
            "eagerness": _normalize_semantic_vad_eagerness(semantic_vad_eagerness),
            "create_response": True,
            "interrupt_response": False,
        }

    return {
        "type": "server_vad",
        "threshold": max(0.0, min(1.0, vad_threshold)),
        "prefix_padding_ms": max(0, int(vad_prefix_padding_ms)),
        "silence_duration_ms": max(100, int(vad_silence_duration_ms)),
        "create_response": True,
        "interrupt_response": False,
    }


def _normalize_semantic_vad_eagerness(value: str) -> str:
    normalized = value.strip().casefold()
    if normalized in {"low", "medium", "high", "auto"}:
        return normalized
    return "high"
