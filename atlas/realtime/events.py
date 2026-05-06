from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class RealtimeEventType(StrEnum):
    SESSION_CREATED = "session.created"
    SESSION_UPDATED = "session.updated"
    INPUT_AUDIO_BUFFER_SPEECH_STARTED = "input_audio_buffer.speech_started"
    RESPONSE_CREATED = "response.created"
    RESPONSE_CANCELLED = "response.cancelled"
    RESPONSE_DONE = "response.done"
    RESPONSE_OUTPUT_ITEM_ADDED = "response.output_item.added"
    RESPONSE_OUTPUT_ITEM_CREATED = "response.output_item.created"
    RESPONSE_OUTPUT_ITEM_DONE = "response.output_item.done"
    RESPONSE_FUNCTION_CALL_ARGUMENTS_DONE = "response.function_call_arguments.done"
    RESPONSE_OUTPUT_AUDIO_DELTA = "response.output_audio.delta"
    ERROR = "error"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class RealtimeEvent:
    type: str
    payload: dict[str, Any] = field(default_factory=dict)
    raw_event: dict[str, Any] = field(default_factory=dict)
    event_id: str | None = None

    @property
    def is_error(self) -> bool:
        return self.type == RealtimeEventType.ERROR

    @property
    def is_tool_call(self) -> bool:
        return is_tool_call_event(self.raw_event)


KNOWN_EVENT_TYPES = {event_type.value for event_type in RealtimeEventType}


def normalize_realtime_event(raw_event: Mapping[str, Any]) -> RealtimeEvent:
    event = dict(raw_event)
    event_type = event.get("type")
    if not isinstance(event_type, str) or not event_type.strip():
        event_type = RealtimeEventType.UNKNOWN.value
    else:
        event_type = event_type.strip()

    event_id = event.get("event_id")
    return RealtimeEvent(
        type=event_type,
        payload=event,
        raw_event=event,
        event_id=event_id if isinstance(event_id, str) else None,
    )


def is_tool_call_event(raw_event: Mapping[str, Any]) -> bool:
    event_type = raw_event.get("type")
    if event_type == RealtimeEventType.RESPONSE_FUNCTION_CALL_ARGUMENTS_DONE:
        return True

    if event_type == RealtimeEventType.RESPONSE_OUTPUT_ITEM_DONE:
        item = raw_event.get("item")
        return isinstance(item, Mapping) and item.get("type") == "function_call"

    if event_type == RealtimeEventType.RESPONSE_DONE:
        response = raw_event.get("response")
        if not isinstance(response, Mapping):
            return False
        output = response.get("output")
        return isinstance(output, list) and any(
            isinstance(item, Mapping) and item.get("type") == "function_call" for item in output
        )

    return bool(
        isinstance(event_type, str)
        and "function_call" in event_type
        and isinstance(raw_event.get("name"), str)
    )


def extract_error_message(raw_event: Mapping[str, Any]) -> str:
    error = raw_event.get("error")
    if isinstance(error, Mapping):
        message = error.get("message") or error.get("code") or error.get("type")
        if isinstance(message, str) and message.strip():
            return message.strip()
    message = raw_event.get("message")
    if isinstance(message, str) and message.strip():
        return message.strip()
    return "Unknown realtime error."
