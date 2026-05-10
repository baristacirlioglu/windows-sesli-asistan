from __future__ import annotations

import base64
import binascii
import json
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from atlas.app.config import AtlasConfig
from atlas.app.control_plane import normalize_voice_input_mode
from atlas.app.errors import technical_error_message, user_facing_error_message
from atlas.app.lifecycle import AtlasLifecycle, AtlasState, normalize_turkish_command
from atlas.audio.pipeline import (
    INPUT_AUDIO_BUFFER_APPEND_EVENT,
    AudioPipeline,
)
from atlas.audio.wake_word import WakeWordEvent, WakeWordListener
from atlas.memory.service import AtlasMemory
from atlas.realtime.client import RealtimeClient, RealtimeTransportError
from atlas.realtime.events import (
    RealtimeEvent,
    RealtimeEventType,
    extract_error_message,
    normalize_realtime_event,
)
from atlas.realtime.latency import RealtimeLatencySnapshot, RealtimeLatencyTracer
from atlas.realtime.session import RealtimeSessionState
from atlas.safety.masking import preview_text

logger = logging.getLogger(__name__)

ASSISTANT_PLAYBACK_ECHO_GUARD_MARGIN_SECONDS = 0.25


class ConversationRecordKind(StrEnum):
    WAKE_WORD = "wake_word"
    SESSION_STARTED = "session_started"
    SESSION_CLOSED = "session_closed"
    SESSION_TIMEOUT = "session_timeout"
    USER_TEXT = "user_text"
    USER_AUDIO = "user_audio"
    ASSISTANT_TEXT = "assistant_text"
    ASSISTANT_AUDIO = "assistant_audio"
    REALTIME_EVENT = "realtime_event"
    TOOL_RESULT = "tool_result"
    PUSH_TO_TALK_STARTED = "push_to_talk_started"
    PUSH_TO_TALK_FINISHED = "push_to_talk_finished"
    PUSH_TO_TALK_RESPONSE_COMPLETED = "push_to_talk_response_completed"
    PUSH_TO_TALK_CANCELLED = "push_to_talk_cancelled"
    ASSISTANT_INTERRUPTED = "assistant_interrupted"
    SLEEP_REQUESTED = "sleep_requested"
    WAKE_REQUESTED = "wake_requested"
    SHUTDOWN_REQUESTED = "shutdown_requested"
    ERROR = "error"


@dataclass(frozen=True)
class ConversationRecord:
    kind: ConversationRecordKind
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class AssistantPlaybackState:
    response_id: str | None = None
    item_id: str | None = None
    content_index: int = 0
    audio_played_ms: int = 0
    in_progress: bool = False

    def reset(self) -> None:
        self.response_id = None
        self.item_id = None
        self.content_index = 0
        self.audio_played_ms = 0
        self.in_progress = False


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
        telemetry: object | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.config = config
        self.lifecycle = lifecycle
        self.wake_word_listener = wake_word_listener
        self.realtime_client = realtime_client
        self.audio_pipeline = audio_pipeline
        self.memory = memory
        self.telemetry = telemetry
        self._clock = clock or time.monotonic
        self.latency_tracer = RealtimeLatencyTracer(clock=clock)
        self.last_error: str | None = None
        self._history: list[ConversationRecord] = []
        self._wake_callback_registered = False
        self._active_session_start_index: int | None = None
        self._active_input_source: str | None = None
        self._active_session_last_activity_at: float | None = None
        self._push_to_talk_response_listeners: list[Callable[[RealtimeEvent], None]] = []
        self._active_assistant_playback = AssistantPlaybackState()
        self._input_paused_for_assistant_playback = False
        self._assistant_playback_echo_guard_until = 0.0

    @property
    def history(self) -> list[ConversationRecord]:
        return list(self._history)

    @property
    def is_active(self) -> bool:
        return self.lifecycle.state is AtlasState.ACTIVE and self.realtime_client.connected

    @property
    def active_input_source(self) -> str | None:
        return self._active_input_source

    @property
    def latency_snapshot(self) -> RealtimeLatencySnapshot:
        return self.latency_tracer.snapshot()

    @property
    def is_push_to_talk_active(self) -> bool:
        return self._active_input_source == "push_to_talk"

    def add_push_to_talk_response_listener(
        self,
        listener: Callable[[RealtimeEvent], None],
    ) -> None:
        if listener not in self._push_to_talk_response_listeners:
            self._push_to_talk_response_listeners.append(listener)

    def remove_push_to_talk_response_listener(
        self,
        listener: Callable[[RealtimeEvent], None],
    ) -> None:
        if listener in self._push_to_talk_response_listeners:
            self._push_to_talk_response_listeners.remove(listener)

    def start(self) -> bool:
        self._ensure_wake_word_callback_registered()
        if normalize_voice_input_mode(self.config.voice_input_mode) != "wake_word":
            if self.wake_word_listener.is_running:
                self.wake_word_listener.stop()
            logger.info(
                "conversation_orchestrator_started_without_wake_word",
                extra={"voice_input_mode": self.config.voice_input_mode},
            )
            return True

        started = self.wake_word_listener.start()
        if started:
            logger.info("conversation_orchestrator_started")
        return started

    def stop(self) -> None:
        self.close_active_session()
        self.wake_word_listener.stop()
        logger.info("conversation_orchestrator_stopped")

    def handle_wake_word(self, event: WakeWordEvent) -> bool:
        if normalize_voice_input_mode(self.config.voice_input_mode) != "wake_word":
            logger.info(
                "orchestration_wake_word_ignored_voice_mode",
                extra={"voice_input_mode": self.config.voice_input_mode},
            )
            return False

        if self.is_push_to_talk_active:
            logger.info("orchestration_wake_word_ignored_push_to_talk_active")
            return False

        if self.lifecycle.state is AtlasState.SHUTTING_DOWN:
            logger.info("orchestration_wake_word_ignored_shutting_down")
            return False

        if (
            self.realtime_client.connected
            and self.audio_pipeline
            and self.audio_pipeline.is_running
        ):
            logger.info("orchestration_wake_word_ignored_session_already_active")
            return False

        self._record(
            ConversationRecordKind.WAKE_WORD,
            phrase=event.phrase,
            confidence=event.confidence,
            provider=event.provider,
        )
        return self.start_active_conversation(event=event, input_source="wake_word")

    def start_active_conversation(
        self,
        *,
        event: WakeWordEvent | None = None,
        force_real_transport: bool = False,
        input_source: str | None = None,
    ) -> bool:
        if self.lifecycle.state is AtlasState.SHUTTING_DOWN:
            return False

        requested_source = input_source or ("wake_word" if event is not None else "manual")
        if self._active_input_source and self._active_input_source != requested_source:
            logger.info(
                "conversation_start_ignored_input_source_active",
                extra={
                    "active_input_source": self._active_input_source,
                    "requested_input_source": requested_source,
                },
            )
            return False

        if self.lifecycle.state is not AtlasState.ACTIVE:
            if event is not None:
                self.lifecycle.wake_word_detected(event)
            else:
                self.lifecycle.start_active_session(source=requested_source)

        if self.wake_word_listener.is_running:
            self.wake_word_listener.stop()

        sent_before = len(self.realtime_client.sent_events)
        try:
            if self.realtime_client.connected:
                session = self.realtime_client.session
                if session is None:
                    raise RuntimeError("Realtime session is connected without session state.")
            else:
                self.latency_tracer.mark_session_connect_started()
                session = self.realtime_client.connect(force_real_transport=force_real_transport)
                self._record_sent_events_since(sent_before)
                if session.state is RealtimeSessionState.ERROR:
                    raise RuntimeError(session.last_error or "Realtime session failed.")
                self.latency_tracer.mark_session_connected()
                self._record_latency_snapshot("session_connect")

            if self.audio_pipeline and (
                not self.audio_pipeline.is_running or not self.audio_pipeline.is_input_enabled
            ):
                self.audio_pipeline.start()
        except Exception as exc:
            technical_error = technical_error_message(exc) or "Conversation start failed."
            self.last_error = technical_error
            self.latency_tracer.mark_error(technical_error)
            logger.exception(
                "conversation_start_failed",
                extra={"user_error": user_facing_error_message(exc)},
            )
            self._record(
                ConversationRecordKind.ERROR,
                message=technical_error,
                user_message=user_facing_error_message(exc),
            )
            self.close_active_session()
            self._resume_wake_word_listening()
            return False

        self._active_input_source = requested_source
        self._mark_active_session_activity()
        self.latency_tracer.mark_turn_started()
        self._record(
            ConversationRecordKind.SESSION_STARTED,
            session_id=session.session_id or session.local_session_id,
            session_state=session.state.value,
            lifecycle_state=self.lifecycle.state.value,
            input_source=requested_source,
        )
        self._record_telemetry(
            "conversation.session_started",
            {
                "input_source": requested_source,
                "session_state": session.state.value,
                "latency": self.latency_snapshot.to_dict(),
            },
        )
        logger.info(
            "conversation_session_started",
            extra={
                "session_id": session.session_id or session.local_session_id,
                "session_state": session.state.value,
            },
        )
        return True

    def preconnect_realtime(self, *, force_real_transport: bool = False) -> bool:
        if self.lifecycle.state is AtlasState.SHUTTING_DOWN:
            return False
        if self.realtime_client.connected:
            return True

        sent_before = len(self.realtime_client.sent_events)
        try:
            self.latency_tracer.mark_session_connect_started()
            session = self.realtime_client.connect(force_real_transport=force_real_transport)
            self._record_sent_events_since(sent_before)
            if session.state is RealtimeSessionState.ERROR:
                raise RuntimeError(session.last_error or "Realtime session failed.")
            self.latency_tracer.mark_session_connected()
            self._record_latency_snapshot("preconnect")
        except Exception as exc:
            self.last_error = str(exc)
            self.latency_tracer.mark_error(str(exc))
            logger.warning("realtime_preconnect_failed", extra={"error": str(exc)})
            self._record(ConversationRecordKind.ERROR, message=f"Realtime preconnect: {exc}")
            self._record_telemetry("realtime.preconnect_failed", {"error": str(exc)})
            return False

        logger.info(
            "realtime_preconnected",
            extra={"session_state": session.state.value, "model": self.config.model},
        )
        self._record_telemetry(
            "realtime.preconnected",
            {"session_state": session.state.value, "latency": self.latency_snapshot.to_dict()},
        )
        return True

    def begin_push_to_talk(self) -> bool:
        if not _is_push_to_talk_mode(self.config.voice_input_mode):
            logger.info(
                "push_to_talk_begin_ignored_voice_mode",
                extra={"voice_input_mode": self.config.voice_input_mode},
            )
            return False
        if self._active_input_source and self._active_input_source != "push_to_talk":
            logger.info(
                "push_to_talk_begin_ignored_input_source_active",
                extra={"active_input_source": self._active_input_source},
            )
            return False

        if self.wake_word_listener.is_running:
            self.wake_word_listener.stop()

        if not self.start_active_conversation(input_source="push_to_talk"):
            return False

        sent_before = len(self.realtime_client.sent_events)
        try:
            self.interrupt_active_assistant_response(reason="push_to_talk_begin")
            self.realtime_client.clear_input_audio_buffer()
        except Exception as exc:
            self.last_error = str(exc)
            self.latency_tracer.mark_error(str(exc))
            logger.warning("push_to_talk_clear_buffer_failed", extra={"error": str(exc)})
            self._record(ConversationRecordKind.ERROR, message=f"PTT clear buffer: {exc}")
            self.cancel_push_to_talk()
            return False

        self._record_sent_events_since(sent_before)
        self.latency_tracer.mark_turn_started()
        self._record(
            ConversationRecordKind.PUSH_TO_TALK_STARTED,
            lifecycle_state=self.lifecycle.state.value,
        )
        return True

    def finish_push_to_talk_input(self) -> bool:
        if self._active_input_source != "push_to_talk":
            logger.info("push_to_talk_finish_ignored_not_active")
            return False

        if self.audio_pipeline and self.audio_pipeline.is_running:
            self.audio_pipeline.pause_input()

        sent_before = len(self.realtime_client.sent_events)
        try:
            self.realtime_client.commit_audio_turn()
        except Exception as exc:
            self.last_error = str(exc)
            self.latency_tracer.mark_error(str(exc))
            logger.warning("push_to_talk_commit_failed", extra={"error": str(exc)})
            self._record(ConversationRecordKind.ERROR, message=f"PTT commit: {exc}")
            self.cancel_push_to_talk()
            return False

        self._record_sent_events_since(sent_before)
        self._record(
            ConversationRecordKind.PUSH_TO_TALK_FINISHED,
            lifecycle_state=self.lifecycle.state.value,
        )
        return True

    def complete_push_to_talk_response(self) -> None:
        if self._active_input_source != "push_to_talk":
            return
        self.close_active_session()
        self.lifecycle.finish_active_session(next_state=AtlasState.IDLE)
        self._record(
            ConversationRecordKind.PUSH_TO_TALK_RESPONSE_COMPLETED,
            lifecycle_state=self.lifecycle.state.value,
        )

    def cancel_push_to_talk(self) -> None:
        if self._active_input_source != "push_to_talk":
            return
        self.close_active_session()
        self.lifecycle.finish_active_session(next_state=AtlasState.IDLE)
        self._record(
            ConversationRecordKind.PUSH_TO_TALK_CANCELLED,
            lifecycle_state=self.lifecycle.state.value,
        )

    def record_push_to_talk_error(self, event: RealtimeEvent | Mapping[str, Any]) -> None:
        raw_event = event.raw_event if isinstance(event, RealtimeEvent) else dict(event)
        message = extract_error_message(raw_event)
        self.last_error = message
        self.latency_tracer.mark_error(message)
        self._record(
            ConversationRecordKind.ERROR,
            message=message,
            source="push_to_talk",
        )

    def close_active_session(self) -> None:
        self._input_paused_for_assistant_playback = False
        self._assistant_playback_echo_guard_until = 0.0
        self._active_session_last_activity_at = None
        did_close = False
        if self.audio_pipeline and self.audio_pipeline.is_running:
            self.audio_pipeline.stop()
            did_close = True

        session = self.realtime_client.session
        if session is not None and session.state is not RealtimeSessionState.CLOSED:
            self.realtime_client.close_session()
            did_close = True

        if did_close:
            self._active_input_source = None
            self._record(
                ConversationRecordKind.SESSION_CLOSED,
                lifecycle_state=self.lifecycle.state.value,
            )

    def handle_user_text(self, text: str) -> AtlasState:
        clean_text = text.strip()
        if not clean_text:
            return self.lifecycle.state

        self._record(ConversationRecordKind.USER_TEXT, text=clean_text, source="local")
        self._apply_user_preference_command(clean_text)
        control_command = _classify_control_command(clean_text)
        if control_command == "sleep":
            return self.enter_sleep_mode()
        if control_command == "wake":
            return self.wake_from_sleep()
        if control_command == "shutdown":
            return self.shutdown()

        if not self.realtime_client.connected:
            self.start_active_conversation(input_source="manual")

        if self.realtime_client.connected:
            sent_before = len(self.realtime_client.sent_events)
            self.realtime_client.send_user_text(clean_text)
            self._record_sent_events_since(sent_before)
            self._mark_active_session_activity()
        return self.lifecycle.state

    def interrupt_active_assistant_response(self, *, reason: str) -> bool:
        playback = self._active_assistant_playback
        if not (playback.in_progress or playback.response_id or playback.item_id):
            return False

        audio_end_ms = max(0, int(playback.audio_played_ms))
        if playback.in_progress or playback.response_id:
            self.realtime_client.cancel_response()
        if playback.item_id and audio_end_ms >= 0:
            self.realtime_client.truncate_conversation_item(
                item_id=playback.item_id,
                content_index=playback.content_index,
                audio_end_ms=audio_end_ms,
            )

        self.latency_tracer.mark_interruption(audio_end_ms=audio_end_ms)
        self._record(
            ConversationRecordKind.ASSISTANT_INTERRUPTED,
            reason=reason,
            response_id=playback.response_id,
            item_id=playback.item_id,
            audio_end_ms=audio_end_ms,
        )
        playback.reset()
        return True

    def pump_audio_once(self) -> bool:
        self._resume_input_after_assistant_playback()
        if not self.audio_pipeline or not self.realtime_client.connected:
            return False

        sent_before = len(self.realtime_client.sent_events)
        try:
            did_send = self.audio_pipeline.pump_microphone_once()
        except RealtimeTransportError as exc:
            self._recover_from_transport_error(exc, operation="audio")
            return False
        except Exception as exc:
            technical_error = technical_error_message(exc) or "Audio pipeline failed."
            self.last_error = technical_error
            self.latency_tracer.mark_error(technical_error)
            logger.exception(
                "audio_pipeline_pump_failed",
                extra={"user_error": user_facing_error_message(exc)},
            )
            self._record(
                ConversationRecordKind.ERROR,
                message=technical_error,
                user_message=user_facing_error_message(exc),
            )
            self.close_active_session()
            self._resume_wake_word_listening()
            return False

        if did_send:
            self._record_sent_events_since(sent_before)
            self._mark_active_session_activity()
        return did_send

    def handle_next_realtime_event(self) -> RealtimeEvent | None:
        if not self.realtime_client.connected:
            return None

        sent_before = len(self.realtime_client.sent_events)
        try:
            event = self.realtime_client.handle_next_event()
        except RealtimeTransportError as exc:
            self._recover_from_transport_error(exc, operation="receive")
            return None

        if event is None:
            return None

        try:
            self._handle_realtime_side_effects(event, sent_before=sent_before)
        except RealtimeTransportError as exc:
            self._recover_from_transport_error(exc, operation="receive_side_effect")
            return None
        return event

    def handle_realtime_event(self, event: RealtimeEvent | Mapping[str, Any]) -> RealtimeEvent:
        sent_before = len(self.realtime_client.sent_events)
        realtime_event = self.realtime_client.handle_event(event)
        try:
            self._handle_realtime_side_effects(realtime_event, sent_before=sent_before)
        except RealtimeTransportError as exc:
            self._recover_from_transport_error(exc, operation="event_side_effect")
        return realtime_event

    def enter_sleep_mode(self) -> AtlasState:
        self._record(ConversationRecordKind.SLEEP_REQUESTED)
        self.close_active_session()
        self.lifecycle.enter_sleep_mode()
        self._resume_wake_word_listening()
        logger.info("conversation_entered_sleep_mode", extra={"state": self.lifecycle.state})
        return self.lifecycle.state

    def wake_from_sleep(self) -> AtlasState:
        self._record(ConversationRecordKind.WAKE_REQUESTED)
        if self.lifecycle.state is AtlasState.SLEEPING:
            self.lifecycle.return_to_idle()
        self._resume_wake_word_listening()
        logger.info("conversation_wake_requested", extra={"state": self.lifecycle.state})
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
        self._mark_active_session_activity()
        self._track_realtime_response_lifecycle(event)

        user_text = _extract_user_text(event)
        if user_text:
            self._record(ConversationRecordKind.USER_TEXT, text=user_text, source="realtime")
            self._apply_user_preference_command(user_text)
            control_command = _classify_control_command(user_text)
            if control_command == "sleep":
                self.enter_sleep_mode()
            elif control_command == "wake":
                self.wake_from_sleep()
            elif control_command == "shutdown":
                self.shutdown()

        assistant_text = _extract_assistant_text(event)
        if assistant_text:
            self._record(ConversationRecordKind.ASSISTANT_TEXT, text=assistant_text)

        audio_handled = False
        if event.type == RealtimeEventType.INPUT_AUDIO_BUFFER_SPEECH_STARTED:
            if self._should_ignore_speech_started_as_echo():
                logger.info(
                    "speech_started_ignored_during_assistant_playback",
                    extra={
                        "input_source": self._active_input_source,
                        "audio_played_ms": self._active_assistant_playback.audio_played_ms,
                    },
                )
                self._record(
                    ConversationRecordKind.REALTIME_EVENT,
                    event_type="input_audio_buffer.speech_started_ignored_echo",
                )
            elif self.audio_pipeline:
                self.audio_pipeline.handle_realtime_event(event)
                self.interrupt_active_assistant_response(reason="speech_started")
        elif self.audio_pipeline:
            audio_handled = self.audio_pipeline.handle_realtime_event(event)

        if audio_handled:
            self._track_assistant_audio_delta(event)
            self._pause_input_for_assistant_playback()
            self._record(ConversationRecordKind.ASSISTANT_AUDIO, event_type=str(event.type))

        self._record_sent_events_since(sent_before)
        self._notify_push_to_talk_response_listeners(event)

    def _track_realtime_response_lifecycle(self, event: RealtimeEvent) -> None:
        raw_event = event.raw_event
        event_type = raw_event.get("type")
        if event_type == RealtimeEventType.RESPONSE_CREATED:
            response_id = _extract_response_id(raw_event)
            self._active_assistant_playback = AssistantPlaybackState(
                response_id=response_id,
                in_progress=True,
            )
            return

        if event_type in {
            RealtimeEventType.RESPONSE_OUTPUT_ITEM_ADDED,
            RealtimeEventType.RESPONSE_OUTPUT_ITEM_CREATED,
        }:
            item = raw_event.get("item")
            if isinstance(item, Mapping):
                item_id = item.get("id")
                if isinstance(item_id, str) and item_id.strip():
                    self._active_assistant_playback.item_id = item_id.strip()
                    self._active_assistant_playback.content_index = _extract_content_index(
                        raw_event
                    )
                    self._active_assistant_playback.in_progress = True
            return

        if event_type in {RealtimeEventType.RESPONSE_DONE, RealtimeEventType.RESPONSE_CANCELLED}:
            self._extend_assistant_playback_guard(
                max(
                    0.0,
                    self.config.audio_output_jitter_buffer_ms / 1000.0
                    + ASSISTANT_PLAYBACK_ECHO_GUARD_MARGIN_SECONDS,
                )
            )
            self._active_assistant_playback.reset()
            self._resume_input_after_assistant_playback()

    def expire_idle_active_session(self) -> bool:
        if self.lifecycle.state is not AtlasState.ACTIVE:
            return False
        if self._active_input_source != "wake_word":
            return False
        if not self.realtime_client.connected:
            return False

        timeout_seconds = max(
            0.0,
            float(self.config.realtime_wake_session_idle_timeout_seconds),
        )
        if timeout_seconds <= 0:
            return False

        last_activity = self._active_session_last_activity_at
        if last_activity is None:
            self._mark_active_session_activity()
            return False
        idle_seconds = self._clock() - last_activity
        if idle_seconds < timeout_seconds:
            return False

        logger.info(
            "wake_word_realtime_session_idle_timeout",
            extra={"idle_seconds": idle_seconds, "timeout_seconds": timeout_seconds},
        )
        self._record(
            ConversationRecordKind.SESSION_TIMEOUT,
            idle_seconds=idle_seconds,
            timeout_seconds=timeout_seconds,
            input_source=self._active_input_source,
        )
        self.close_active_session()
        self._resume_wake_word_listening()
        return True

    def _track_assistant_audio_delta(self, event: RealtimeEvent) -> None:
        duration_ms = _audio_delta_duration_ms(
            event.raw_event,
            sample_rate=self.config.audio_sample_rate,
            channels=self.config.audio_channels,
            sample_width=self.config.audio_sample_width,
        )
        if duration_ms is None:
            return
        self._active_assistant_playback.in_progress = True
        self._active_assistant_playback.audio_played_ms += duration_ms
        self._extend_assistant_playback_guard(duration_ms / 1000.0)
        before = self.latency_snapshot.first_assistant_audio_ms
        self.latency_tracer.mark_first_assistant_audio()
        if before is None and self.latency_snapshot.first_assistant_audio_ms is not None:
            self._record_latency_snapshot("first_assistant_audio")

    def _extend_assistant_playback_guard(self, duration_seconds: float) -> None:
        if self.config.audio_fake_mode or duration_seconds <= 0:
            return
        now = self._clock()
        self._assistant_playback_echo_guard_until = (
            max(
                now,
                self._assistant_playback_echo_guard_until,
            )
            + duration_seconds
        )

    def _pause_input_for_assistant_playback(self) -> None:
        if self.config.audio_fake_mode or self._input_paused_for_assistant_playback:
            return
        if self._active_input_source == "push_to_talk":
            return
        if not self.audio_pipeline or not self.audio_pipeline.is_input_enabled:
            return
        self.audio_pipeline.pause_input()
        self._input_paused_for_assistant_playback = True
        logger.info("audio_input_paused_for_assistant_playback_echo_guard")

    def _resume_input_after_assistant_playback(self) -> None:
        if not self._input_paused_for_assistant_playback:
            return
        if self._clock() < self._assistant_playback_echo_guard_until:
            return
        self._input_paused_for_assistant_playback = False
        self._assistant_playback_echo_guard_until = 0.0
        if self._active_input_source == "push_to_talk":
            return
        if not self.audio_pipeline or not self.audio_pipeline.is_running:
            return
        if not self.realtime_client.connected or self.lifecycle.state is not AtlasState.ACTIVE:
            return
        try:
            self.audio_pipeline.start()
        except Exception as exc:
            technical_error = technical_error_message(exc) or "Audio input resume failed."
            self.last_error = technical_error
            self.latency_tracer.mark_error(technical_error)
            logger.exception(
                "audio_input_resume_after_playback_failed",
                extra={"user_error": user_facing_error_message(exc)},
            )
            self._record(
                ConversationRecordKind.ERROR,
                message=technical_error,
                user_message=user_facing_error_message(exc),
            )
            self.close_active_session()

    def _should_ignore_speech_started_as_echo(self) -> bool:
        if self.config.audio_fake_mode:
            return False
        if not self._input_paused_for_assistant_playback:
            return False
        if self._active_input_source == "push_to_talk":
            return False
        playback = self._active_assistant_playback
        return (
            playback.in_progress
            or bool(playback.response_id or playback.item_id)
            or self._clock() < self._assistant_playback_echo_guard_until
        )

    def _resume_wake_word_listening(self) -> None:
        if self.lifecycle.state is AtlasState.SHUTTING_DOWN:
            return
        if normalize_voice_input_mode(self.config.voice_input_mode) != "wake_word":
            if self.lifecycle.state is AtlasState.ACTIVE:
                self.lifecycle.finish_active_session(next_state=AtlasState.IDLE)
            return

        self._ensure_wake_word_callback_registered()
        self.wake_word_listener.reset_cooldown()
        started = self.wake_word_listener.start()
        if not started and self.lifecycle.state is AtlasState.ACTIVE:
            self.lifecycle.finish_active_session(next_state=AtlasState.IDLE)
        if started and self.lifecycle.state is not AtlasState.LISTENING:
            self.lifecycle.start_wake_word_listening()

    def _recover_from_transport_error(
        self,
        exc: RealtimeTransportError,
        *,
        operation: str,
    ) -> None:
        error = str(exc)
        self.last_error = error
        self.latency_tracer.mark_error(error)
        logger.warning(
            "realtime_transport_error_during_runtime",
            extra={"operation": operation, "error": error},
        )
        self._record(
            ConversationRecordKind.ERROR,
            message=f"Transport error during {operation}: {error}",
        )
        self._record_telemetry(
            "realtime.transport_error",
            {"operation": operation, "message": error},
        )
        self.close_active_session()
        self._resume_wake_word_listening()

    def _mark_active_session_activity(self) -> None:
        if self.lifecycle.state is AtlasState.ACTIVE and self._active_input_source:
            self._active_session_last_activity_at = self._clock()

    def _attempt_bounded_reconnect(self) -> bool:
        max_attempts = max(0, int(self.config.realtime_reconnect_max_attempts))
        if max_attempts <= 0 or self.lifecycle.state is AtlasState.SHUTTING_DOWN:
            return False

        for attempt in range(1, max_attempts + 1):
            backoff = max(0.0, float(self.config.realtime_reconnect_backoff_seconds))
            if backoff:
                time.sleep(backoff)

            sent_before = len(self.realtime_client.sent_events)
            self.latency_tracer.mark_reconnect_started()
            try:
                session = self.realtime_client.connect()
                self._record_sent_events_since(sent_before)
                if session.state is RealtimeSessionState.ERROR:
                    raise RealtimeTransportError(session.last_error or "Realtime reconnect failed.")
            except Exception as retry_exc:
                self.last_error = str(retry_exc)
                self.latency_tracer.mark_error(str(retry_exc))
                logger.warning(
                    "realtime_reconnect_attempt_failed",
                    extra={
                        "attempt": attempt,
                        "max_attempts": max_attempts,
                        "error": str(retry_exc),
                    },
                )
                self._record_telemetry(
                    "realtime.reconnect_attempt",
                    {
                        "attempt": attempt,
                        "max_attempts": max_attempts,
                        "success": False,
                        "error": str(retry_exc),
                    },
                )
                continue

            self.last_error = None
            self.latency_tracer.mark_reconnect_finished()
            self._record_latency_snapshot("reconnect")
            self._record_telemetry(
                "realtime.reconnect_attempt",
                {
                    "attempt": attempt,
                    "max_attempts": max_attempts,
                    "success": True,
                    "latency": self.latency_snapshot.to_dict(),
                },
            )
            logger.info(
                "realtime_reconnect_attempt_succeeded",
                extra={"attempt": attempt, "max_attempts": max_attempts},
            )
            return True

        return False

    def _notify_push_to_talk_response_listeners(self, event: RealtimeEvent) -> None:
        if (
            self._active_input_source != "push_to_talk"
            or (event.type != RealtimeEventType.RESPONSE_DONE and not event.is_error)
            or event.is_tool_call
        ):
            return

        for listener in list(self._push_to_talk_response_listeners):
            try:
                listener(event)
            except Exception:
                logger.exception("push_to_talk_response_listener_failed")

    def _ensure_wake_word_callback_registered(self) -> None:
        if self._wake_callback_registered:
            return
        self.wake_word_listener.add_callback(self.handle_wake_word)
        self._wake_callback_registered = True

    def _record_sent_events_since(self, sent_before: int) -> None:
        for event in self.realtime_client.sent_events[sent_before:]:
            event_type = event.get("type")
            if event_type == INPUT_AUDIO_BUFFER_APPEND_EVENT:
                self.latency_tracer.mark_first_audio_frame_sent()
                self._record_latency_snapshot("first_audio_frame")
                self._record(
                    ConversationRecordKind.USER_AUDIO,
                    event_type=event_type,
                    audio_bytes=_encoded_audio_byte_count(event.get("audio")),
                )
                continue

            if event_type == "response.create":
                self.latency_tracer.mark_response_requested()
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

    def _record_latency_snapshot(self, source: str) -> None:
        self._record_telemetry(
            "realtime.latency",
            {"source": source, "latency": self.latency_snapshot.to_dict()},
        )

    def _record_telemetry(self, event_type: str, data: Mapping[str, Any]) -> None:
        record = getattr(self.telemetry, "record", None)
        if not callable(record):
            return
        try:
            record(event_type, data)
        except Exception:
            logger.exception("conversation_telemetry_record_failed")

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

    def _apply_user_preference_command(self, text: str) -> None:
        if not _is_turkish_language_request(text):
            return

        if self.memory and self.memory.effective_enabled:
            try:
                self.memory.set_preference("preferred_language", "Türkçe", source="user")
            except Exception:
                logger.exception("conversation_language_preference_persist_failed")

        if self.realtime_client.connected:
            try:
                self.realtime_client.update_session()
            except Exception:
                logger.exception("conversation_language_preference_session_update_failed")


def _classify_control_command(text: str) -> str | None:
    normalized = normalize_turkish_command(text)
    if normalized in {"uyku moduna gec", "uykuya gec", "uyku"}:
        return "sleep"
    if normalized in {"uyan", "atlas uyan", "uyandir"}:
        return "wake"
    if normalized in {"kendini kapat", "kapat", "atlas kapat"}:
        return "shutdown"
    return None


def _is_push_to_talk_mode(value: object) -> bool:
    return normalize_voice_input_mode(value) in {
        "push_to_talk_hold",
        "push_to_talk_toggle",
    }


def _is_turkish_language_request(text: str) -> bool:
    normalized = normalize_turkish_command(text)
    return any(
        phrase in normalized
        for phrase in (
            "turkce konus",
            "turkce cevap ver",
            "turkce yanit ver",
            "benimle turkce konus",
        )
    )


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


def _audio_delta_duration_ms(
    event: Mapping[str, Any],
    *,
    sample_rate: int,
    channels: int,
    sample_width: int,
) -> int | None:
    delta = event.get("delta")
    if not isinstance(delta, str) or not delta.strip():
        return None
    try:
        byte_count = len(base64.b64decode(delta, validate=True))
    except (binascii.Error, ValueError):
        return None

    bytes_per_ms = max(1, sample_rate * channels * sample_width / 1000)
    return max(0, int(round(byte_count / bytes_per_ms)))


def _extract_response_id(raw_event: Mapping[str, Any]) -> str | None:
    response_id = raw_event.get("response_id")
    if isinstance(response_id, str) and response_id.strip():
        return response_id.strip()

    response = raw_event.get("response")
    if isinstance(response, Mapping):
        nested_id = response.get("id")
        if isinstance(nested_id, str) and nested_id.strip():
            return nested_id.strip()
    return None


def _extract_content_index(raw_event: Mapping[str, Any]) -> int:
    for key in ("content_index", "output_index"):
        value = raw_event.get(key)
        if isinstance(value, int):
            return max(0, value)
    return 0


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
