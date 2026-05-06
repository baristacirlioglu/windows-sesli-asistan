from __future__ import annotations

from atlas.app.lifecycle import AtlasLifecycle
from atlas.app.main import main, pump_realtime_io_once, run_runtime_loop


def test_mock_trigger_entrypoint_regression(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)

    assert main(["--mock-trigger"]) == 0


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
