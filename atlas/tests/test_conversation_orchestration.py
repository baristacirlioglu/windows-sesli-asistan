from __future__ import annotations

import base64
import json
from collections.abc import Mapping
from typing import Any, ClassVar

from atlas.app.config import AtlasConfig
from atlas.app.lifecycle import AtlasLifecycle, AtlasState
from atlas.app.orchestration import AtlasConversationOrchestrator, ConversationRecordKind
from atlas.audio.microphone import AudioFrame, FakeMicrophoneInput
from atlas.audio.pipeline import AudioPipeline, build_input_audio_buffer_append_event
from atlas.audio.speaker import FakeSpeakerOutput
from atlas.audio.wake_word import MockWakeWordProvider, WakeWordListener
from atlas.realtime.client import FakeRealtimeTransport, RealtimeClient
from atlas.realtime.tool_bridge import ToolBridge
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.policies import SafetyPolicy
from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.registry import ToolRegistry
from atlas.tools.schemas import ToolResult


class OrchestrationTestTool(BaseTool):
    name: ClassVar[str] = "test.low"
    description: ClassVar[str] = "Low risk orchestration test tool."
    risk_level: ClassVar[RiskLevel] = RiskLevel.LOW
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"value": {"type": "string"}},
    }

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        return ToolResult(success=True, message="ok", data={"value": args.get("value")})


def make_config() -> AtlasConfig:
    return AtlasConfig(
        openai_api_key=None,
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        confirm_high_risk=True,
    )


def make_orchestrator(
    *,
    incoming_events: list[dict[str, Any]] | None = None,
    microphone_frames: list[AudioFrame] | None = None,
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
    config = make_config()
    lifecycle = AtlasLifecycle()
    provider = MockWakeWordProvider(wake_word=config.wake_word)
    listener = WakeWordListener(config=config, provider=provider, lifecycle=lifecycle)
    registry = ToolRegistry([OrchestrationTestTool()])
    bridge = ToolBridge(registry, SafetyPolicy(), ConfirmationManager())
    transport = FakeRealtimeTransport(incoming_events=incoming_events)
    client = RealtimeClient(
        config,
        registry=registry,
        tool_bridge=bridge,
        transport=transport,
    )
    speaker = FakeSpeakerOutput()
    pipeline = AudioPipeline(
        microphone=FakeMicrophoneInput(microphone_frames),
        speaker=speaker,
        realtime_sink=client,
    )
    orchestrator = AtlasConversationOrchestrator(
        config=config,
        lifecycle=lifecycle,
        wake_word_listener=listener,
        realtime_client=client,
        audio_pipeline=pipeline,
    )
    return orchestrator, provider, listener, lifecycle, client, transport, pipeline, speaker


def record_kinds(orchestrator: AtlasConversationOrchestrator) -> list[ConversationRecordKind]:
    return [record.kind for record in orchestrator.history]


def start_active_conversation() -> tuple[
    AtlasConversationOrchestrator,
    MockWakeWordProvider,
    WakeWordListener,
    AtlasLifecycle,
    RealtimeClient,
    FakeRealtimeTransport,
    AudioPipeline,
    FakeSpeakerOutput,
]:
    orchestrator, provider, listener, lifecycle, client, transport, pipeline, speaker = (
        make_orchestrator()
    )

    assert orchestrator.start()
    provider.trigger()

    return orchestrator, provider, listener, lifecycle, client, transport, pipeline, speaker


def test_wake_word_starts_realtime_session_and_audio_pipeline() -> None:
    orchestrator, provider, listener, lifecycle, client, transport, pipeline, _ = (
        start_active_conversation()
    )

    assert lifecycle.state is AtlasState.ACTIVE
    assert client.connected
    assert pipeline.is_running
    assert not listener.is_running
    assert transport.sent_events[0]["type"] == "session.update"
    assert transport.sent_events[0]["session"]["output_modalities"] == ["audio"]
    assert ConversationRecordKind.WAKE_WORD in record_kinds(orchestrator)
    assert ConversationRecordKind.SESSION_STARTED in record_kinds(orchestrator)

    provider.trigger()
    wake_word_records = [
        kind for kind in record_kinds(orchestrator) if kind == ConversationRecordKind.WAKE_WORD
    ]
    assert len(wake_word_records) == 1


def test_preconnected_realtime_starts_audio_pipeline_on_wake_word() -> None:
    orchestrator, provider, listener, lifecycle, client, _, pipeline, _ = make_orchestrator()

    assert orchestrator.start()
    assert orchestrator.preconnect_realtime()
    assert client.connected
    assert not pipeline.is_running
    assert listener.is_running

    provider.trigger()

    assert lifecycle.state is AtlasState.ACTIVE
    assert client.connected
    assert pipeline.is_running
    assert not listener.is_running
    assert ConversationRecordKind.SESSION_STARTED in record_kinds(orchestrator)


def test_audio_pipeline_pumps_microphone_frame_through_orchestration() -> None:
    frame = AudioFrame(data=b"\x01\x00", sample_rate=24000, channels=1, sample_width=2)
    orchestrator, provider, _, _, _, transport, _, _ = make_orchestrator(microphone_frames=[frame])

    assert orchestrator.start()
    provider.trigger()
    assert orchestrator.pump_audio_once()

    assert transport.sent_events[-1] == build_input_audio_buffer_append_event(frame)
    user_audio_records = [
        record
        for record in orchestrator.history
        if record.kind is ConversationRecordKind.USER_AUDIO
    ]
    assert user_audio_records[0].payload["audio_bytes"] == len(frame.data)


def test_realtime_audio_output_is_played_and_recorded() -> None:
    orchestrator, provider, _, _, _, transport, _, speaker = make_orchestrator()
    payload = b"\x03\x00\x04\x00"

    assert orchestrator.start()
    provider.trigger()
    transport.queue_event(
        {
            "type": "response.output_audio.delta",
            "delta": base64.b64encode(payload).decode("ascii"),
        }
    )

    event = orchestrator.handle_next_realtime_event()

    assert event is not None
    assert speaker.written_frames[0].data == payload
    assert ConversationRecordKind.REALTIME_EVENT in record_kinds(orchestrator)
    assert ConversationRecordKind.ASSISTANT_AUDIO in record_kinds(orchestrator)


def test_tool_call_result_event_is_recorded() -> None:
    orchestrator, provider, _, _, _, transport, _, _ = make_orchestrator()

    assert orchestrator.start()
    provider.trigger()
    transport.queue_event(
        {
            "type": "response.function_call_arguments.done",
            "response_id": "resp_1",
            "call_id": "call_1",
            "name": "test.low",
            "arguments": '{"value": "atlas"}',
        }
    )
    transport.queue_event(
        {
            "type": "response.done",
            "response": {
                "id": "resp_1",
                "output": [
                    {
                        "type": "function_call",
                        "call_id": "call_1",
                        "name": "test.low",
                        "arguments": '{"value": "atlas"}',
                    }
                ],
            },
        }
    )

    orchestrator.handle_next_realtime_event()
    orchestrator.handle_next_realtime_event()

    tool_result_event = transport.sent_events[-2]
    assert tool_result_event["item"]["type"] == "function_call_output"
    tool_output = json.loads(tool_result_event["item"]["output"])
    assert tool_output["success"] is True
    assert tool_output["data"]["value"] == "atlas"

    tool_records = [
        record
        for record in orchestrator.history
        if record.kind is ConversationRecordKind.TOOL_RESULT
    ]
    assert tool_records[0].payload["call_id"] == "call_1"
    assert tool_records[0].payload["output"]["success"] is True


def test_sleep_command_closes_session_and_restarts_wake_word_listening() -> None:
    orchestrator, provider, listener, lifecycle, client, _, pipeline, _ = (
        start_active_conversation()
    )

    state = orchestrator.handle_user_text("uyku moduna ge\u00e7")

    assert state is AtlasState.LISTENING
    assert lifecycle.state is AtlasState.LISTENING
    assert not client.connected
    assert not pipeline.is_running
    assert listener.is_running
    assert ConversationRecordKind.SLEEP_REQUESTED in record_kinds(orchestrator)

    provider.trigger()

    assert lifecycle.state is AtlasState.ACTIVE
    assert client.connected
    assert pipeline.is_running


def test_realtime_transcript_sleep_command_returns_to_wake_word_listening() -> None:
    orchestrator, _, listener, lifecycle, client, _, pipeline, _ = start_active_conversation()

    orchestrator.handle_realtime_event(
        {
            "type": "conversation.item.input_audio_transcription.completed",
            "transcript": "uyku moduna gec",
        }
    )

    assert lifecycle.state is AtlasState.LISTENING
    assert not client.connected
    assert not pipeline.is_running
    assert listener.is_running


def test_shutdown_command_cleans_up_and_ignores_wake_word() -> None:
    orchestrator, provider, listener, lifecycle, client, _, pipeline, _ = (
        start_active_conversation()
    )

    state = orchestrator.handle_user_text("kendini kapat")

    assert state is AtlasState.SHUTTING_DOWN
    assert lifecycle.state is AtlasState.SHUTTING_DOWN
    assert not client.connected
    assert not pipeline.is_running
    assert not listener.is_running
    assert provider.trigger() is None
    assert ConversationRecordKind.SHUTDOWN_REQUESTED in record_kinds(orchestrator)
