from __future__ import annotations

from pathlib import Path

from atlas.app.config import AtlasConfig
from atlas.app.lifecycle import AtlasLifecycle
from atlas.app.main import (
    _parse_args,
    main,
    pump_realtime_io_once,
    run_runtime_loop,
    runtime_startup_messages,
)


def make_config(**overrides: object) -> AtlasConfig:
    values = {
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


def test_mock_trigger_entrypoint_regression(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)

    assert main(["--mock-trigger"]) == 0


def test_runtime_startup_messages_explain_safe_first_run(tmp_path: Path) -> None:
    config = make_config()

    messages = runtime_startup_messages(config, env_file=tmp_path / ".env")

    assert any("No OPENAI_API_KEY" in message for message in messages)
    assert any("Realtime is in safe/mock mode" in message for message in messages)
    assert any("does not listen to your microphone" in message for message in messages)
    assert any("Audio fake mode is on" in message for message in messages)


def test_runtime_startup_messages_explain_wake_word_fallback() -> None:
    config = make_config(
        openai_api_key="test-key",
        realtime_enabled=True,
        realtime_mock_mode=False,
        audio_fake_mode=False,
        wake_word_provider="windows_speech",
    )

    messages = runtime_startup_messages(config, active_wake_provider="mock")

    assert any("windows_speech fell back to mock" in message for message in messages)
    assert any("--live-realtime-now" in message for message in messages)


def test_live_realtime_now_cli_flag_is_accepted() -> None:
    args = _parse_args(["--live-realtime-now"])

    assert args.live_realtime_now is True


def test_runtime_loop_pumps_active_realtime_until_shutdown() -> None:
    lifecycle = AtlasLifecycle()
    lifecycle.start_wake_word_listening()

    class FakeRealtimeClient:
        connected = True

    class FakeOrchestrator:
        realtime_client = FakeRealtimeClient()

        def __init__(self) -> None:
            self.pump_count = 0
            self.event_count = 0

        def pump_audio_once(self) -> bool:
            self.pump_count += 1
            return self.pump_count == 1

        def handle_next_realtime_event(self) -> None:
            self.event_count += 1
            lifecycle.shutdown()

    orchestrator = FakeOrchestrator()

    run_runtime_loop(orchestrator, lifecycle, idle_sleep_seconds=0.001)

    assert orchestrator.pump_count == 2
    assert orchestrator.event_count == 1


def test_realtime_io_pump_drains_ready_audio_and_events() -> None:
    class FakeRealtimeClient:
        connected = True

    class FakeOrchestrator:
        realtime_client = FakeRealtimeClient()

        def __init__(self) -> None:
            self.audio_results = [True, True, True, False]
            self.event_results = [object(), object(), None]
            self.pump_count = 0
            self.event_count = 0

        def pump_audio_once(self) -> bool:
            self.pump_count += 1
            return self.audio_results.pop(0)

        def handle_next_realtime_event(self) -> object | None:
            self.event_count += 1
            return self.event_results.pop(0)

    orchestrator = FakeOrchestrator()

    did_work = pump_realtime_io_once(orchestrator, max_audio_frames=10, max_events=10)

    assert did_work is True
    assert orchestrator.pump_count == 4
    assert orchestrator.event_count == 3
