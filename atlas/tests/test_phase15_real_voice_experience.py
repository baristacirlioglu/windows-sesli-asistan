from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, ClassVar

import pytest

from atlas.app.config import AtlasConfig
from atlas.app.lifecycle import AtlasLifecycle, AtlasState
from atlas.app.orchestration import AtlasConversationOrchestrator, ConversationRecordKind
from atlas.audio.health import build_live_audio_checklist
from atlas.audio.microphone import AudioDeviceError, AudioFrame, FakeMicrophoneInput
from atlas.audio.pipeline import AudioPipeline
from atlas.audio.speaker import FakeSpeakerOutput
from atlas.audio.wake_word import MockWakeWordProvider, WakeWordListener, describe_wake_word_setup
from atlas.memory.personalization import build_personalized_instructions
from atlas.memory.preferences import Preference
from atlas.realtime.client import FakeRealtimeTransport, RealtimeClient
from atlas.realtime.instructions import REALTIME_SYSTEM_INSTRUCTIONS
from atlas.realtime.tool_bridge import ToolBridge
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.policies import SafetyPolicy
from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.registry import ToolRegistry
from atlas.tools.schemas import ToolResult
from atlas.ui.assistant import build_assistant_window_view, render_assistant_window_html
from atlas.ui.confirmation import HeadlessConfirmationUI
from atlas.ui.settings import SettingsController, render_settings_shell_html
from atlas.ui.status import build_status_model


class FailingAudioComponent:
    is_running = False

    def __init__(self, message: str) -> None:
        self.message = message

    def start(self) -> None:
        raise RuntimeError(self.message)

    def stop(self) -> None:
        return


class HighRiskPhase15Tool(BaseTool):
    name: ClassVar[str] = "test.phase15_high"
    description: ClassVar[str] = "High risk Phase 15 test tool."
    risk_level: ClassVar[RiskLevel] = RiskLevel.HIGH
    input_schema: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}}

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        _ = args
        return ToolResult(success=True, message="should not run")


def make_config(**overrides: object) -> AtlasConfig:
    values: dict[str, object] = {
        "openai_api_key": None,
        "model": "gpt-realtime-mini",
        "wake_word": "hey atlas",
        "wake_word_provider": "mock",
        "wake_word_cooldown_seconds": 2.0,
        "wake_word_confidence_threshold": 0.5,
        "log_level": "INFO",
        "confirm_high_risk": True,
    }
    values.update(overrides)
    return AtlasConfig(**values)


def test_live_audio_checklist_reports_stream_failures_without_real_devices() -> None:
    config = make_config(audio_fake_mode=False)

    checklist = build_live_audio_checklist(
        config,
        microphone=FailingAudioComponent("driver busy"),
        speaker=FailingAudioComponent("output device gone"),
        check_streams=True,
    )
    checks = {check.check_id: check for check in checklist.checks}

    assert checklist.has_failures is True
    assert checks["sample_format"].status == "pass"
    assert checks["microphone_start"].status == "fail"
    assert checks["microphone_start"].user_message == "Microphone could not start."
    assert checks["microphone_start"].technical_detail == "driver busy"
    assert checks["speaker_start"].status == "fail"
    assert checks["speaker_start"].technical_detail == "output device gone"


def test_audio_pipeline_rejects_mismatched_microphone_format_before_send() -> None:
    frame = AudioFrame(data=b"\x00\x00", sample_rate=16000, channels=1, sample_width=2)
    transport = FakeRealtimeTransport()
    transport.connect()
    pipeline = AudioPipeline(
        microphone=FakeMicrophoneInput([frame]),
        speaker=FakeSpeakerOutput(),
        realtime_sink=transport,
        sample_rate=24000,
        channels=1,
        sample_width=2,
    )

    pipeline.start()

    with pytest.raises(AudioDeviceError, match="Audio format mismatch"):
        pipeline.pump_microphone_once()

    assert transport.sent_events == []


def test_orchestrator_records_user_copy_for_audio_format_errors() -> None:
    config = make_config()
    atlas_lifecycle = AtlasLifecycle()
    provider = MockWakeWordProvider(wake_word=config.wake_word)
    listener = WakeWordListener(config=config, provider=provider, lifecycle=atlas_lifecycle)
    transport = FakeRealtimeTransport()
    client = RealtimeClient(config, transport=transport)
    pipeline = AudioPipeline(
        microphone=FakeMicrophoneInput(
            [AudioFrame(data=b"\x00\x00", sample_rate=16000, channels=1, sample_width=2)]
        ),
        speaker=FakeSpeakerOutput(),
        realtime_sink=client,
        sample_rate=24000,
        channels=1,
        sample_width=2,
    )
    orchestrator = AtlasConversationOrchestrator(
        config=config,
        lifecycle=atlas_lifecycle,
        wake_word_listener=listener,
        realtime_client=client,
        audio_pipeline=pipeline,
    )

    assert atlas_lifecycle.state is AtlasState.IDLE
    assert orchestrator.start_active_conversation()
    assert orchestrator.pump_audio_once() is False

    error_records = [
        record for record in orchestrator.history if record.kind is ConversationRecordKind.ERROR
    ]
    error = error_records[-1]
    assert "Audio format mismatch" in error.payload["message"]
    assert error.payload["user_message"] == (
        "Audio format mismatch. Check sample rate and channel settings."
    )


def test_settings_expose_real_audio_and_wake_word_setup_controls(tmp_path) -> None:
    settings_path = tmp_path / "atlas_settings.json"
    controller = SettingsController(make_config(settings_path=str(settings_path)))

    result = controller.save(
        {
            "wake_word_model_path": str(tmp_path / "hey-atlas.onnx"),
            "wake_word_inference_framework": "onnx",
            "wake_word_allow_mock_fallback": False,
            "audio_sample_rate": 16000,
            "audio_channels": 1,
            "audio_sample_width": 2,
            "audio_frame_duration_ms": 40,
            "audio_buffer_frames": 12,
            "audio_output_jitter_buffer_ms": 220,
        }
    )
    document = json.loads(settings_path.read_text(encoding="utf-8"))
    html = render_settings_shell_html(result.view)

    assert result.success is True
    assert document["settings"]["wake_word_model_path"].endswith("hey-atlas.onnx")
    assert document["settings"]["wake_word_allow_mock_fallback"] is False
    assert document["settings"]["audio_sample_rate"] == 16000
    assert result.view.audio_output_jitter_buffer_ms == 220
    assert "Wake model path" in html
    assert "Speaker jitter ms" in html


def test_status_and_assistant_surface_audio_and_wake_fallback_truth(tmp_path) -> None:
    config = make_config(
        wake_word_provider="openwakeword",
        wake_word_model_path=str(tmp_path / "missing.onnx"),
        audio_fake_mode=True,
        audio_input_device="Studio Mic",
        audio_output_device="Desk Speakers",
    )

    status = build_status_model(
        state=AtlasState.LISTENING,
        wake_word=config.wake_word,
        wake_word_provider=config.wake_word_provider,
        wake_word_setup=describe_wake_word_setup(config),
        audio_summary=build_live_audio_checklist(config).to_status_summary(),
    )
    view = build_assistant_window_view(status)
    html = render_assistant_window_html(view)

    assert status.wake_word_mock_fallback_active is True
    assert status.wake_word_active_provider == "mock"
    assert view.audio_label == "Fake audio active"
    assert "Studio Mic" in view.audio_detail
    assert "mock fallback active" in html


def test_high_risk_tool_has_spoken_and_ui_confirmation_copy_without_mutation() -> None:
    ui = HeadlessConfirmationUI()
    manager = ConfirmationManager(ui=ui)
    bridge = ToolBridge(
        ToolRegistry([HighRiskPhase15Tool()]),
        SafetyPolicy(confirm_high_risk=True),
        manager,
    )

    result = bridge.handle_tool_call({"name": "test.phase15_high", "arguments": {}})

    assert result.success is False
    assert result.pending_confirmation_id is not None
    assert result.message == "Bu islem icin onay gerekiyor. Atlas penceresindeki onayi bekliyorum."
    assert result.data["spoken_confirmation_message"] == result.message
    pending_view = ui.pending_confirmations[result.pending_confirmation_id]
    assert pending_view.spoken_prompt == result.message
    assert manager.list_pending()[0].tool_name == "test.phase15_high"


def test_voice_instructions_and_memory_personalization_are_short_and_safe() -> None:
    preferences = (
        Preference("response_style", "short and practical"),
        Preference("user_name", "Mina"),
        Preference("timezone", "Europe/Istanbul"),
        Preference("favorite_apps", "VS Code, Spotify"),
        Preference("favorite_websites", "https://example.com"),
    )

    instructions = build_personalized_instructions(
        REALTIME_SYSTEM_INSTRUCTIONS,
        preferences=preferences,
        memory_enabled=True,
    )

    assert "Sen Atlas" in instructions
    assert '"uyku moduna gec"' in instructions
    assert '"uyan"' in instructions
    assert '"kendini kapat"' in instructions
    assert "Yanit tarzi: short and practical" in instructions
    assert "Hafizayi guvenlik politikasini" in instructions
    assert instructions.count("\n- ") == 4
