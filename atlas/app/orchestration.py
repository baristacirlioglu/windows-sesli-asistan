from __future__ import annotations

import base64
import binascii
import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from atlas.app.config import AtlasConfig
from atlas.app.lifecycle import AtlasLifecycle, AtlasState, normalize_turkish_command
from atlas.audio.pipeline import (
    INPUT_AUDIO_BUFFER_APPEND_EVENT,
    AudioPipeline,
)
from atlas.audio.wake_word import WakeWordEvent, WakeWordListener
from atlas.memory.service import AtlasMemory
from atlas.realtime.client import RealtimeClient, RealtimeTransportError
from atlas.realtime.events import RealtimeEvent, normalize_realtime_event
from atlas.realtime.session import RealtimeSessionState
from atlas.safety.masking import preview_text

logger = logging.getLogger(__name__)


class ConversationRecordKind(StrEnum):
    WAKE_WORD = "wake_word"
    SESSION_STARTED = "session_started"
    SESSION_CLOSED = "session_closed"
    USER_TEXT = "user_text"
    USER_AUDIO = "user_audio"
    ASSISTANT_TEXT = "assistant_text"
    ASSISTANT_AUDIO = "assistant_audio"
    REALTIME_EVENT = "realtime_event"
    TOOL_RESULT = "tool_result"
    SLEEP_REQUESTED = "sleep_requested"
    SHUTDOWN_REQUESTED = "shutdown_requested"
    ERROR = "error"


@dataclass(frozen=True)
class ConversationRecord:
    kind: ConversationRecordKind
    payload: dict[str, Any] = field(default_factory=dict)


class AtlasConversationOrchestrator:
    def __init__(
        self,
        *,
        config: AtlasConfig,
        lifecycle: AtlasLifecycle,
        wake_word_listener: WakeWordListener,
        realtime_client: RealtimeClient,
        audio_pipeline: AudioPipeline | None = None,
        memory: AtlasMemory | None = None,
    ) -> None:
        self.config = config
        self.lifecycle = lifecycle
        self.wake_word_listener = wake_word_listener
        self.realtime_client = realtime_client
        self.audio_pipeline = audio_pipeline
        self.memory = memory
        self.last_error: str | None = None
        self._history: list[ConversationRecord] = []
        self._wake_callback_registered = False
        self._active_session_start_index: int | None = None

    @property
    def history(self) -> list[ConversationRecord]:
        return list(self._history)

    @property
    def is_active(self) -> bool:
        return self.lifecycle.state is AtlasState.ACTIVE and self.realtime_client.connected

    def start(self) -> bool:
        self._ensure_wake_word_callback_registered()
        started = self.wake_word_listener.start()
        if started:
            logger.info("conversation_orchestrator_started")
        return started

    def stop(self) -> None:
        self.close_active_session()
        self.wake_word_listener.stop()
        logger.info("conversation_orchestrator_stopped")

    def handle_wake_word(self, event: WakeWordEvent) -> bool:
        if self.lifecycle.state is AtlasState.SHUTTING_DOWN:
            logger.info("orchestration_wake_word_ignored_shutting_down")
            return False

        if self.realtime_client.connected:
            logger.info("orchestration_wake_word_ignored_session_already_active")
            return False

        self._record(
            ConversationRecordKind.WAKE_WORD,
            phrase=event.phrase,
            confidence=event.confidence,
            provider=event.provider,
        )
        return self.start_active_conversation(event=event)

    def start_active_conversation(
        self,
        *,
        event: WakeWordEvent | None = None,
        force_real_transport: bool = False,
    ) -> bool:
        if self.lifecycle.state is AtlasState.SHUTTING_DOWN:
            return False

        if self.realtime_client.connected:
            return True

        if self.lifecycle.state is not AtlasState.ACTIVE:
            self.lifecycle.wake_word_detected(event)

        if self.wake_word_listener.is_running:
            self.wake_word_listener.stop()

        sent_before = len(self.realtime_client.sent_events)
        try:
            session = self.realtime_client.connect(force_real_transport=force_real_transport)
            self._record_sent_events_since(sent_before)
            if session.state is RealtimeSessionState.ERROR:
                raise RuntimeError(session.last_error or "Realtime session failed.")

            if self.audio_pipeline and not self.audio_pipeline.is_running:
                self.audio_pipeline.start()
        except Exception as exc:
            self.last_error = str(exc)
            logger.exception("conversation_start_failed")
            self._record(ConversationRecordKind.ERROR, message=str(exc))
            self.close_active_session()
            self._resume_wake_word_listening()
            return False

        self._record(
            ConversationRecordKind.SESSION_STARTED,
            session_id=session.session_id or session.local_session_id,
            session_state=session.state.value,
            lifecycle_state=self.lifecycle.state.value,
        )
        logger.info(
            "conversation_session_started",
            extra={
                "session_id": session.session_id or session.local_session_id,
                "session_state": session.state.value,
            },
        )
        return True

    def close_active_session(self) -> None:
        did_close = False
        if self.audio_pipeline and self.audio_pipeline.is_running:
            self.audio_pipeline.stop()
            did_close = True

        session = self.realtime_client.session
        if session is not None and session.state is not RealtimeSessionState.CLOSED:
            self.realtime_client.close_session()
            did_close = True

        if did_close:
            self._record(
                ConversationRecordKind.SESSION_CLOSED,
                lifecycle_state=self.lifecycle.state.value,
            )

    def handle_user_text(self, text: str) -> AtlasState:
        clean_text = text.strip()
        if not clean_text:
            return self.lifecycle.state

        self._record(ConversationRecordKind.USER_TEXT, text=clean_text, source="local")
        control_command = _classify_control_command(clean_text)
        if control_command == "sleep":
            return self.enter_sleep_mode()
        if control_command == "shutdown":
            return self.shutdown()

        if not self.realtime_client.connected:
            self.start_active_conversation()

        if self.realtime_client.connected:
            sent_before = len(self.realtime_client.sent_events)
            self.realtime_client.send_user_text(clean_text)
            self._record_sent_events_since(sent_before)
        return self.lifecycle.state

    def pump_audio_once(self) -> bool:
        if not self.audio_pipeline or not self.realtime_client.connected:
            return False

        sent_before = len(self.realtime_client.sent_events)
        try:
            did_send = self.audio_pipeline.pump_microphone_once()
        except RealtimeTransportError as exc:
            self.last_error = str(exc)
            logger.warning("realtime_transport_error_during_audio_pump", extra={"error": str(exc)})
            self._record(
                ConversationRecordKind.ERROR, message=f"Transport error during audio: {exc}"
            )
            self.close_active_session()
            self._resume_wake_word_listening()
            return False

        if did_send:
            self._record_sent_events_since(sent_before)
        return did_send

    def handle_next_realtime_event(self) -> RealtimeEvent | None:
        if not self.realtime_client.connected:
            return None

        sent_before = len(self.realtime_client.sent_events)
        try:
            event = self.realtime_client.handle_next_event()
        except RealtimeTransportError as exc:
            self.last_error = str(exc)
            logger.warning("realtime_transport_error_during_receive", extra={"error": str(exc)})
            self._record(
                ConversationRecordKind.ERROR, message=f"Transport error during receive: {exc}"
            )
            self.close_active_session()
            self._resume_wake_word_listening()
            return None

        if event is None:
            return None

        self._handle_realtime_side_effects(event, sent_before=sent_before)
        return event

    def handle_realtime_event(self, event: RealtimeEvent | Mapping[str, Any]) -> RealtimeEvent:
        sent_before = len(self.realtime_client.sent_events)
        realtime_event = self.realtime_client.handle_event(event)
        self._handle_realtime_side_effects(realtime_event, sent_before=sent_before)
        return realtime_event

    def enter_sleep_mode(self) -> AtlasState:
        self._record(ConversationRecordKind.SLEEP_REQUESTED)
        self.close_active_session()
        self.lifecycle.enter_sleep_mode()
        self._resume_wake_word_listening()
        logger.info("conversation_entered_sleep_mode", extra={"state": self.lifecycle.state})
        return self.lifecycle.state

    def shutdown(self) -> AtlasState:
        self._record(ConversationRecordKind.SHUTDOWN_REQUESTED)
        try:
            self.close_active_session()
        finally:
            self.wake_word_listener.stop()
            self.lifecycle.shutdown()
        logger.info("conversation_shutdown_requested")
        return self.lifecycle.state

    def _handle_realtime_side_effects(
        self,
        event: RealtimeEvent,
        *,
        sent_before: int,
    ) -> None:
        self._record(ConversationRecordKind.REALTIME_EVENT, event_type=str(event.type))

        user_text = _extract_user_text(event)
        if user_text:
            self._record(ConversationRecordKind.USER_TEXT, text=user_text, source="realtime")
            control_command = _classify_control_command(user_text)
            if control_command == "sleep":
                self.enter_sleep_mode()
            elif control_command == "shutdown":
                self.shutdown()

        assistant_text = _extract_assistant_text(event)
        if assistant_text:
            self._record(ConversationRecordKind.ASSISTANT_TEXT, text=assistant_text)

        if self.audio_pipeline and self.audio_pipeline.handle_realtime_event(event):
            self._record(ConversationRecordKind.ASSISTANT_AUDIO, event_type=str(event.type))

        self._record_sent_events_since(sent_before)

    def _resume_wake_word_listening(self) -> None:
        if self.lifecycle.state is AtlasState.SHUTTING_DOWN:
            return

        self._ensure_wake_word_callback_registered()
        self.wake_word_listener.reset_cooldown()
        if self.wake_word_listener.start() and self.lifecycle.state is not AtlasState.LISTENING:
            self.lifecycle.start_wake_word_listening()

    def _ensure_wake_word_callback_registered(self) -> None:
        if self._wake_callback_registered:
            return
        self.wake_word_listener.add_callback(self.handle_wake_word)
        self._wake_callback_registered = True

    def _record_sent_events_since(self, sent_before: int) -> None:
        for event in self.realtime_client.sent_events[sent_before:]:
            event_type = event.get("type")
            if event_type == INPUT_AUDIO_BUFFER_APPEND_EVENT:
                self._record(
                    ConversationRecordKind.USER_AUDIO,
                    event_type=event_type,
                    audio_bytes=_encoded_audio_byte_count(event.get("audio")),
                )
                continue

            if _is_tool_result_event(event):
                item = event.get("item")
                output = item.get("output") if isinstance(item, Mapping) else None
                self._record(
                    ConversationRecordKind.TOOL_RESULT,
                    call_id=item.get("call_id") if isinstance(item, Mapping) else None,
                    output=_decode_json_object(output),
                )

    def _record(self, kind: ConversationRecordKind, **payload: Any) -> None:
        self._history.append(ConversationRecord(kind=kind, payload=dict(payload)))
        self._persist_record(kind, payload)

    def _persist_record(self, kind: ConversationRecordKind, payload: Mapping[str, Any]) -> None:
        if kind is ConversationRecordKind.SESSION_STARTED:
            self._active_session_start_index = len(self._history) - 1

        if not self.memory:
            return

        try:
            if kind is ConversationRecordKind.USER_TEXT:
                text = payload.get("text")
                if isinstance(text, str):
                    self.memory.record_command(
                        text,
                        source=str(payload.get("source") or "local"),
                        metadata={"record_kind": kind.value},
                    )
            elif kind is ConversationRecordKind.SESSION_CLOSED:
                self._persist_conversation_summary()
        except Exception:
            logger.exception("conversation_memory_persist_failed", extra={"record_kind": kind})

    def _persist_conversation_summary(self) -> None:
        if not self.memory or self._active_session_start_index is None:
            return

        records = self._history[self._active_session_start_index :]
        counts = {
            ConversationRecordKind.USER_TEXT.value: _count_records(
                records,
                ConversationRecordKind.USER_TEXT,
            ),
            ConversationRecordKind.ASSISTANT_TEXT.value: _count_records(
                records,
                ConversationRecordKind.ASSISTANT_TEXT,
            ),
            ConversationRecordKind.USER_AUDIO.value: _count_records(
                records,
                ConversationRecordKind.USER_AUDIO,
            ),
            ConversationRecordKind.ASSISTANT_AUDIO.value: _count_records(
                records,
                ConversationRecordKind.ASSISTANT_AUDIO,
            ),
            ConversationRecordKind.TOOL_RESULT.value: _count_records(
                records,
                ConversationRecordKind.TOOL_RESULT,
            ),
        }
        message_count = sum(counts.values())
        if message_count == 0:
            self._active_session_start_index = None
            return

        parts = [
            f"user_text={counts[ConversationRecordKind.USER_TEXT.value]}",
            f"assistant_text={counts[ConversationRecordKind.ASSISTANT_TEXT.value]}",
            f"user_audio={counts[ConversationRecordKind.USER_AUDIO.value]}",
            f"assistant_audio={counts[ConversationRecordKind.ASSISTANT_AUDIO.value]}",
            f"tool_result={counts[ConversationRecordKind.TOOL_RESULT.value]}",
        ]
        last_user_text = _last_text(records, ConversationRecordKind.USER_TEXT)
        last_assistant_text = _last_text(records, ConversationRecordKind.ASSISTANT_TEXT)
        if last_user_text:
            parts.append(f"last_user={preview_text(last_user_text, limit=48)}")
        if last_assistant_text:
            parts.append(f"last_assistant={preview_text(last_assistant_text, limit=48)}")

        self.memory.record_conversation_summary(
            "Session summary: " + "; ".join(parts),
            source="deterministic",
            message_count=message_count,
            metadata=counts,
        )
        self._active_session_start_index = None


def _classify_control_command(text: str) -> str | None:
    normalized = normalize_turkish_command(text)
    if normalized == "uyku moduna gec":
        return "sleep"
    if normalized == "kendini kapat":
        return "shutdown"
    return None


def _extract_user_text(event: RealtimeEvent | Mapping[str, Any]) -> str | None:
    raw_event = _raw_event(event)
    event_type = raw_event.get("type")
    if event_type in {
        "conversation.item.input_audio_transcription.completed",
        "input_audio_buffer.transcription.completed",
    }:
        return _first_text(raw_event.get("transcript"), raw_event.get("text"))

    item = raw_event.get("item")
    if isinstance(item, Mapping) and item.get("role") == "user":
        return _extract_text_from_content(item.get("content"))
    return None


def _extract_assistant_text(event: RealtimeEvent | Mapping[str, Any]) -> str | None:
    raw_event = _raw_event(event)
    event_type = raw_event.get("type")
    if event_type in {"response.output_text.delta", "response.text.delta"}:
        return _first_text(raw_event.get("delta"), raw_event.get("text"))

    item = raw_event.get("item")
    if isinstance(item, Mapping) and item.get("role") == "assistant":
        return _extract_text_from_content(item.get("content"))
    return None


def _extract_text_from_content(content: Any) -> str | None:
    if isinstance(content, list):
        for part in content:
            if not isinstance(part, Mapping):
                continue
            text = _first_text(part.get("text"), part.get("transcript"))
            if text:
                return text
    return None


def _raw_event(event: RealtimeEvent | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(event, RealtimeEvent):
        return event.raw_event
    return normalize_realtime_event(event).raw_event


def _first_text(*values: Any) -> str | None:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _is_tool_result_event(event: Mapping[str, Any]) -> bool:
    item = event.get("item")
    return (
        event.get("type") == "conversation.item.create"
        and isinstance(item, Mapping)
        and item.get("type") == "function_call_output"
    )


def _decode_json_object(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        decoded = json.loads(value)
    except json.JSONDecodeError:
        return None
    return decoded if isinstance(decoded, dict) else None


def _encoded_audio_byte_count(value: Any) -> int | None:
    if not isinstance(value, str):
        return None
    try:
        return len(base64.b64decode(value, validate=True))
    except (binascii.Error, ValueError):
        return None


def _count_records(
    records: list[ConversationRecord],
    kind: ConversationRecordKind,
) -> int:
    return sum(1 for record in records if record.kind is kind)


def _last_text(
    records: list[ConversationRecord],
    kind: ConversationRecordKind,
) -> str | None:
    for record in reversed(records):
        if record.kind is not kind:
            continue
        text = record.payload.get("text")
        if isinstance(text, str) and text.strip():
            return text.strip()
    return None
