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
) -> dict[str, Any]:
    session: dict[str, Any] = {
        "type": "realtime",
        "model": model,
        "instructions": instructions,
        "output_modalities": output_modalities or ["audio"],
        "tool_choice": tool_choice,
        "audio": {
            "input": {
                "format": {
                    "type": "audio/pcm",
                    "rate": audio_sample_rate,
                },
                "turn_detection": {
                    "type": "semantic_vad",
                },
            },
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
