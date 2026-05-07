from __future__ import annotations

import base64
import json
from collections.abc import Mapping
from dataclasses import replace
from typing import Any, ClassVar

from atlas.app.config import AtlasConfig
from atlas.app.lifecycle import AtlasLifecycle, AtlasState
from atlas.app.orchestration import AtlasConversationOrchestrator, ConversationRecordKind
from atlas.app.push_to_talk import PushToTalkController, PushToTalkState
from atlas.audio.microphone import AudioFrame, FakeMicrophoneInput
from atlas.audio.pipeline import AudioPipeline
from atlas.audio.speaker import FakeSpeakerOutput
from atlas.audio.wake_word import MockWakeWordProvider, WakeWordListener
from atlas.realtime.client import FakeRealtimeTransport, RealtimeClient, RealtimeTransportError
from atlas.realtime.latency import RealtimeLatencySnapshot
from atlas.realtime.tool_bridge import ToolBridge
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.policies import SafetyPolicy
from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.registry import ToolRegistry
from atlas.tools.schemas import ToolResult
from atlas.ui.diagnostics import DiagnosticExporter
from atlas.ui.status import build_status_model


class Phase13TestTool(BaseTool):
    name: ClassVar[str] = "test.low"
    description: ClassVar[str] = "Low risk Phase 13 test tool."
    risk_level: ClassVar[RiskLevel] = RiskLevel.LOW
    input_schema: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}}

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        return ToolResult(success=True, message="ok")


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class RecoveringFakeTransport(FakeRealtimeTransport):
    def __init__(self) -> None:
        super().__init__()
        self.connect_count = 0
        self.close_count = 0
        self.fail_next_receive = True

    def connect(self) -> None:
        self.connect_count += 1
        super().connect()

    def receive_event(self) -> dict[str, Any] | None:
        if self.fail_next_receive:
            self.fail_next_receive = False
            raise RealtimeTransportError("Connection lost")
        return super().receive_event()

    def close(self) -> None:
        self.close_count += 1
        super().close()


def make_config(
    *,
    voice_input_mode: str = "wake_word",
    reconnect_max_attempts: int = 0,
) -> AtlasConfig:
    return AtlasConfig(
        openai_api_key=None,
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        confirm_high_risk=True,
        voice_input_mode=voice_input_mode,
        realtime_reconnect_max_attempts=reconnect_max_attempts,
    )


def make_runtime(
    *,
    config: AtlasConfig | None = None,
    transport: FakeRealtimeTransport | None = None,
    microphone_frames: list[AudioFrame] | None = None,
    clock: FakeClock | None = None,
) -> tuple[
    AtlasConversationOrchestrator,
    MockWakeWordProvider,
    WakeWordListener,
    AtlasLifecycle,
    RealtimeClient,
    FakeRealtimeTransport,
    AudioPipeline,
    FakeSpeakerOutput,
]:
    active_config = config or make_config()
    lifecycle = AtlasLifecycle()
    provider = MockWakeWordProvider(wake_word=active_config.wake_word)
    listener = WakeWordListener(config=active_config, provider=provider, lifecycle=lifecycle)
    registry = ToolRegistry([Phase13TestTool()])
    bridge = ToolBridge(registry, SafetyPolicy(), ConfirmationManager())
    active_transport = transport or FakeRealtimeTransport()
    client = RealtimeClient(
        active_config,
        registry=registry,
        tool_bridge=bridge,
        transport=active_transport,
    )
    speaker = FakeSpeakerOutput()
    pipeline = AudioPipeline(
        microphone=FakeMicrophoneInput(microphone_frames),
        speaker=speaker,
        realtime_sink=client,
    )
    orchestrator = AtlasConversationOrchestrator(
        config=active_config,
        lifecycle=lifecycle,
        wake_word_listener=listener,
        realtime_client=client,
        audio_pipeline=pipeline,
        clock=clock,
    )
    return orchestrator, provider, listener, lifecycle, client, active_transport, pipeline, speaker


def test_speech_started_clears_playback_cancels_and_truncates_active_response() -> None:
    orchestrator, provider, _, _, _, transport, _, speaker = make_runtime()
    payload = b"\x01" * 480

    assert orchestrator.start()
    provider.trigger()
    orchestrator.handle_realtime_event({"type": "response.created", "response": {"id": "resp_1"}})
    orchestrator.handle_realtime_event(
        {
            "type": "response.output_item.added",
            "item": {"id": "item_1", "role": "assistant"},
        }
    )
    orchestrator.handle_realtime_event(
        {
            "type": "response.output_audio.delta",
            "delta": base64.b64encode(payload).decode("ascii"),
        }
    )

    assert speaker.written_frames

    orchestrator.handle_realtime_event({"type": "input_audio_buffer.speech_started"})

    assert speaker.written_frames == []
    assert transport.sent_events[-2] == {"type": "response.cancel"}
    assert transport.sent_events[-1] == {
        "type": "conversation.item.truncate",
        "item_id": "item_1",
        "content_index": 0,
        "audio_end_ms": 10,
    }
    assert orchestrator.latency_snapshot.interruption_cutoff_ms == 10
    assert ConversationRecordKind.ASSISTANT_INTERRUPTED in _record_kinds(orchestrator)


def test_real_audio_echo_guard_ignores_speech_started_during_assistant_playback() -> None:
    config = replace(make_config(), audio_fake_mode=False)
    clock = FakeClock()
    orchestrator, provider, _, _, _, transport, pipeline, speaker = make_runtime(
        config=config,
        clock=clock,
    )
    payload = b"\x01" * 480

    assert orchestrator.start()
    provider.trigger()
    orchestrator.handle_realtime_event({"type": "response.created", "response": {"id": "resp_1"}})
    orchestrator.handle_realtime_event(
        {
            "type": "response.output_item.added",
            "item": {"id": "item_1", "role": "assistant"},
        }
    )
    orchestrator.handle_realtime_event(
        {
            "type": "response.output_audio.delta",
            "delta": base64.b64encode(payload).decode("ascii"),
        }
    )

    assert speaker.written_frames
    assert pipeline.is_running is True
    assert pipeline.is_input_enabled is False

    orchestrator.handle_realtime_event({"type": "input_audio_buffer.speech_started"})

    sent_types = [event.get("type") for event in transport.sent_events]
    assert "response.cancel" not in sent_types
    assert "conversation.item.truncate" not in sent_types
    assert speaker.written_frames
    assert ConversationRecordKind.ASSISTANT_INTERRUPTED not in _record_kinds(orchestrator)

    orchestrator.handle_realtime_event({"type": "response.done", "response": {"id": "resp_1"}})

    assert pipeline.is_input_enabled is False

    orchestrator.handle_realtime_event({"type": "input_audio_buffer.speech_started"})

    sent_types = [event.get("type") for event in transport.sent_events]
    assert "response.cancel" not in sent_types
    assert "conversation.item.truncate" not in sent_types
    assert speaker.written_frames

    clock.advance(0.5)
    orchestrator.pump_audio_once()

    assert pipeline.is_input_enabled is True


def test_latency_snapshot_tracks_connect_first_audio_and_first_assistant_audio() -> None:
    clock = FakeClock()
    frame = AudioFrame(data=b"\x01\x00", sample_rate=24000, channels=1, sample_width=2)
    orchestrator, provider, _, _, _, _, _, _ = make_runtime(
        microphone_frames=[frame],
        clock=clock,
    )

    assert orchestrator.start()
    provider.trigger()
    clock.advance(0.2)
    assert orchestrator.pump_audio_once()

    clock.advance(0.1)
    orchestrator.handle_user_text("Merhaba Atlas")
    clock.advance(0.4)
    orchestrator.handle_realtime_event({"type": "response.created", "response": {"id": "resp_1"}})
    orchestrator.handle_realtime_event(
        {
            "type": "response.output_audio.delta",
            "delta": base64.b64encode(b"\x03" * 480).decode("ascii"),
        }
    )

    snapshot = orchestrator.latency_snapshot
    assert snapshot.session_connect_ms == 0
    assert snapshot.first_audio_frame_ms == 200
    assert snapshot.first_assistant_audio_ms == 400


def test_push_to_talk_down_while_awaiting_response_barges_in_cleanly() -> None:
    config = make_config(voice_input_mode="push_to_talk_hold")
    orchestrator, _, listener, _, _, transport, pipeline, _ = make_runtime(config=config)
    controller = PushToTalkController(config=config, orchestrator=orchestrator)

    assert orchestrator.start()
    assert not listener.is_running
    assert controller.handle_button_down().accepted
    assert controller.handle_button_up().accepted
    orchestrator.handle_realtime_event({"type": "response.created", "response": {"id": "resp_1"}})
    orchestrator.handle_realtime_event(
        {
            "type": "response.output_item.added",
            "item": {"id": "item_1", "role": "assistant"},
        }
    )
    orchestrator.handle_realtime_event(
        {
            "type": "response.output_audio.delta",
            "delta": base64.b64encode(b"\x03" * 480).decode("ascii"),
        }
    )

    result = controller.handle_button_down()

    assert result.accepted is True
    assert controller.state is PushToTalkState.LISTENING
    assert pipeline.is_input_enabled
    assert [event["type"] for event in transport.sent_events[-3:]] == [
        "response.cancel",
        "conversation.item.truncate",
        "input_audio_buffer.clear",
    ]


def test_transport_error_closes_and_uses_bounded_reconnect_before_wake_mode_resume() -> None:
    clock = FakeClock()
    transport = RecoveringFakeTransport()
    config = make_config(reconnect_max_attempts=1)
    orchestrator, provider, listener, lifecycle, client, _, _, _ = make_runtime(
        config=config,
        transport=transport,
        clock=clock,
    )

    assert orchestrator.start()
    provider.trigger()
    clock.advance(0.25)

    event = orchestrator.handle_next_realtime_event()

    assert event is None
    assert client.connected
    assert transport.connect_count == 2
    assert transport.close_count == 1
    assert listener.is_running
    assert lifecycle.state is AtlasState.LISTENING
    assert orchestrator.last_error is None
    assert orchestrator.latency_snapshot.reconnect_attempts == 1
    assert orchestrator.latency_snapshot.reconnect_ms is not None


def test_status_and_diagnostic_payload_include_latency_snapshot(tmp_path) -> None:
    snapshot = RealtimeLatencySnapshot(
        session_connect_ms=12,
        first_audio_frame_ms=34,
        first_assistant_audio_ms=56,
        interruption_cutoff_ms=78,
        reconnect_ms=90,
        reconnect_attempts=1,
    )
    status = build_status_model(
        state=AtlasState.ACTIVE,
        wake_word="hey atlas",
        realtime_latency=snapshot,
    )
    export_path = tmp_path / "diagnostics.json"

    DiagnosticExporter().export(
        output_path=export_path,
        status=status,
        settings={"model": "gpt-realtime-mini"},
    )
    payload = json.loads(export_path.read_text(encoding="utf-8"))

    assert status.realtime_latency["session_connect_ms"] == 12
    assert payload["status"]["realtime_latency"]["first_assistant_audio_ms"] == 56


def _record_kinds(orchestrator: AtlasConversationOrchestrator) -> list[ConversationRecordKind]:
    return [record.kind for record in orchestrator.history]
