from __future__ import annotations

import base64
from collections.abc import Mapping
from typing import Any, ClassVar

from atlas.app.config import AtlasConfig
from atlas.app.lifecycle import AtlasLifecycle, AtlasState
from atlas.app.orchestration import AtlasConversationOrchestrator, ConversationRecordKind
from atlas.app.push_to_talk import PushToTalkController, PushToTalkState
from atlas.audio.microphone import AudioFrame, FakeMicrophoneInput
from atlas.audio.pipeline import AudioPipeline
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
from atlas.ui.status import build_status_model
from atlas.ui.tray import TrayApp


class PushToTalkTestTool(BaseTool):
    name: ClassVar[str] = "test.low"
    description: ClassVar[str] = "Low risk PTT test tool."
    risk_level: ClassVar[RiskLevel] = RiskLevel.LOW
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"value": {"type": "string"}},
    }

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        return ToolResult(success=True, message="ok", data={"value": args.get("value")})


def make_config(voice_input_mode: str = "push_to_talk_hold") -> AtlasConfig:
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
    )


def make_runtime(
    *,
    voice_input_mode: str = "push_to_talk_hold",
    microphone_frames: list[AudioFrame] | None = None,
    incoming_events: list[dict[str, Any]] | None = None,
) -> tuple[
    AtlasConfig,
    PushToTalkController,
    AtlasConversationOrchestrator,
    MockWakeWordProvider,
    WakeWordListener,
    AtlasLifecycle,
    RealtimeClient,
    FakeRealtimeTransport,
    AudioPipeline,
    FakeSpeakerOutput,
]:
    config = make_config(voice_input_mode)
    lifecycle = AtlasLifecycle()
    provider = MockWakeWordProvider(wake_word=config.wake_word)
    listener = WakeWordListener(config=config, provider=provider, lifecycle=lifecycle)
    registry = ToolRegistry([PushToTalkTestTool()])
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
    controller = PushToTalkController(config=config, orchestrator=orchestrator)
    return (
        config,
        controller,
        orchestrator,
        provider,
        listener,
        lifecycle,
        client,
        transport,
        pipeline,
        speaker,
    )


def test_hold_mode_down_up_commits_audio_turn_and_returns_idle_after_response() -> None:
    frame = AudioFrame(data=b"\x01\x00", sample_rate=24000, channels=1, sample_width=2)
    payload = b"\x03\x00"
    (
        _,
        controller,
        orchestrator,
        _,
        listener,
        lifecycle,
        _,
        transport,
        pipeline,
        speaker,
    ) = make_runtime(microphone_frames=[frame])

    assert orchestrator.start()
    assert not listener.is_running

    down = controller.handle_button_down()

    assert down.accepted is True
    assert controller.state is PushToTalkState.LISTENING
    assert lifecycle.state is AtlasState.ACTIVE
    assert pipeline.is_running
    assert pipeline.is_input_enabled
    assert transport.sent_events[0]["type"] == "session.update"
    assert transport.sent_events[0]["session"]["audio"]["input"]["turn_detection"] is None
    assert transport.sent_events[1] == {"type": "input_audio_buffer.clear"}

    assert orchestrator.pump_audio_once()

    up = controller.handle_button_up()

    assert up.accepted is True
    assert controller.state is PushToTalkState.AWAITING_RESPONSE
    assert pipeline.is_running
    assert not pipeline.is_input_enabled
    assert transport.sent_events[-2] == {"type": "input_audio_buffer.commit"}
    assert transport.sent_events[-1]["type"] == "response.create"

    transport.queue_event(
        {
            "type": "response.output_audio.delta",
            "delta": base64.b64encode(payload).decode("ascii"),
        }
    )
    transport.queue_event({"type": "response.done", "response": {"output": []}})

    orchestrator.handle_next_realtime_event()
    orchestrator.handle_next_realtime_event()

    assert speaker.written_frames[0].data == payload
    assert controller.state is PushToTalkState.IDLE
    assert lifecycle.state is AtlasState.IDLE
    assert not pipeline.is_running
    assert not orchestrator.realtime_client.connected
    assert ConversationRecordKind.PUSH_TO_TALK_STARTED in _record_kinds(orchestrator)
    assert ConversationRecordKind.PUSH_TO_TALK_FINISHED in _record_kinds(orchestrator)
    assert ConversationRecordKind.PUSH_TO_TALK_RESPONSE_COMPLETED in _record_kinds(orchestrator)


def test_toggle_mode_uses_first_press_to_start_and_second_press_to_finish() -> None:
    _, controller, orchestrator, *_ = make_runtime(voice_input_mode="push_to_talk_toggle")

    assert controller.handle_button_down().accepted is True
    assert controller.state is PushToTalkState.LISTENING

    assert controller.handle_button_up().accepted is False
    assert controller.state is PushToTalkState.LISTENING

    assert controller.handle_button_down().accepted is True
    assert controller.state is PushToTalkState.AWAITING_RESPONSE

    orchestrator.handle_realtime_event({"type": "response.done", "response": {"output": []}})

    assert controller.state is PushToTalkState.IDLE
    assert orchestrator.lifecycle.state is AtlasState.IDLE


def test_push_to_talk_cancel_resets_ui_state_and_closes_session() -> None:
    _, controller, orchestrator, _, _, lifecycle, client, _, pipeline, _ = make_runtime()

    assert controller.handle_button_down().accepted is True
    result = controller.cancel()

    assert result.accepted is True
    assert controller.state is PushToTalkState.IDLE
    assert lifecycle.state is AtlasState.IDLE
    assert client.connected is False
    assert not pipeline.is_running
    assert ConversationRecordKind.PUSH_TO_TALK_CANCELLED in _record_kinds(orchestrator)


def test_push_to_talk_response_error_surfaces_in_status_and_activity() -> None:
    _, controller, orchestrator, _, _, lifecycle, client, _, pipeline, _ = make_runtime()

    assert controller.handle_button_down().accepted is True
    assert controller.handle_button_up().accepted is True
    orchestrator.handle_realtime_event(
        {
            "type": "error",
            "error": {"message": "PTT response failed"},
        }
    )

    assert controller.state is PushToTalkState.ERROR
    assert orchestrator.last_error == "PTT response failed"
    assert lifecycle.state is AtlasState.IDLE
    assert client.connected is False
    assert not pipeline.is_running
    assert ConversationRecordKind.ERROR in _record_kinds(orchestrator)
    assert ConversationRecordKind.PUSH_TO_TALK_CANCELLED in _record_kinds(orchestrator)


def test_push_to_talk_active_ignores_wake_word_session_start() -> None:
    _, controller, orchestrator, provider, listener, _, _, _, _, _ = make_runtime()

    assert orchestrator.start()
    assert controller.handle_button_down().accepted is True
    listener.start()
    provider.trigger()

    assert controller.state is PushToTalkState.LISTENING
    assert _record_kinds(orchestrator).count(ConversationRecordKind.WAKE_WORD) == 0
    assert _record_kinds(orchestrator).count(ConversationRecordKind.SESSION_STARTED) == 1


def test_manual_mode_rejects_push_to_talk_and_does_not_start_wake_listener() -> None:
    _, controller, orchestrator, _, listener, lifecycle, *_ = make_runtime(
        voice_input_mode="manual"
    )

    assert orchestrator.start()
    result = controller.handle_button_down()

    assert result.accepted is False
    assert result.reason == "unsupported_voice_input_mode"
    assert controller.state is PushToTalkState.IDLE
    assert lifecycle.state is AtlasState.IDLE
    assert not listener.is_running


def test_status_model_exposes_push_to_talk_state_for_ui_contract() -> None:
    config = make_config()
    status = build_status_model(
        state=AtlasState.ACTIVE,
        wake_word=config.wake_word,
        voice_input_mode=config.voice_input_mode,
        push_to_talk_state=PushToTalkState.LISTENING.value,
        push_to_talk_hotkey=config.push_to_talk_hotkey,
    )

    assert status.push_to_talk_state == "listening"
    assert status.push_to_talk_active is True
    assert status.push_to_talk_hotkey == "ctrl+space"
    assert status.message == "Push to talk listening"

    tray = TrayApp()
    tray.sync_from_runtime(
        state=AtlasState.ACTIVE,
        config=config,
        push_to_talk_state=PushToTalkState.AWAITING_RESPONSE.value,
    )

    assert tray.status.push_to_talk_state == "awaiting_response"
    assert tray.status.push_to_talk_active is True
    assert tray.status.message == "Push to talk responding"


def _record_kinds(orchestrator: AtlasConversationOrchestrator) -> list[ConversationRecordKind]:
    return [record.kind for record in orchestrator.history]
