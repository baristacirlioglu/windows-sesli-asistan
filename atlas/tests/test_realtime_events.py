from __future__ import annotations

from atlas.realtime.events import (
    RealtimeEventType,
    extract_error_message,
    is_tool_call_event,
    normalize_realtime_event,
)


def test_known_event_type_is_normalized() -> None:
    event = normalize_realtime_event({"type": "session.created", "session": {"id": "sess_1"}})

    assert event.type == RealtimeEventType.SESSION_CREATED
    assert event.payload["session"]["id"] == "sess_1"


def test_unknown_event_is_preserved_as_generic_event() -> None:
    event = normalize_realtime_event({"type": "custom.future_event", "value": 42})

    assert event.type == "custom.future_event"
    assert event.raw_event["value"] == 42


def test_missing_event_type_becomes_unknown() -> None:
    event = normalize_realtime_event({"value": 42})

    assert event.type == RealtimeEventType.UNKNOWN
    assert event.raw_event["value"] == 42


def test_error_event_message_is_extracted() -> None:
    raw_event = {"type": "error", "error": {"message": "Bad request"}}

    event = normalize_realtime_event(raw_event)

    assert event.is_error
    assert extract_error_message(event.raw_event) == "Bad request"


def test_function_call_event_is_detected_tolerantly() -> None:
    assert is_tool_call_event(
        {
            "type": "response.output_item.done",
            "item": {"type": "function_call", "name": "test.low"},
        }
    )
