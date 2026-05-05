from __future__ import annotations

from unittest.mock import MagicMock

from atlas.app.config import AtlasConfig
from atlas.app.lifecycle import AtlasLifecycle, AtlasState
from atlas.app.orchestration import AtlasConversationOrchestrator, ConversationRecordKind
from atlas.audio.wake_word import WakeWordListener
from atlas.realtime.client import RealtimeClient, RealtimeTransportError


def test_orchestrator_recovers_from_transport_error_during_receive() -> None:
    config = AtlasConfig(
        openai_api_key="test-key",
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        confirm_high_risk=True,
    )
    lifecycle = AtlasLifecycle()
    lifecycle.state = AtlasState.ACTIVE

    wake_word_listener = MagicMock(spec=WakeWordListener)
    wake_word_listener.is_running = False

    realtime_client = MagicMock(spec=RealtimeClient)
    realtime_client.connected = True
    realtime_client.sent_events = []
    realtime_client.session = MagicMock()
    realtime_client.handle_next_event.side_effect = RealtimeTransportError("Connection lost")

    orchestrator = AtlasConversationOrchestrator(
        config=config,
        lifecycle=lifecycle,
        wake_word_listener=wake_word_listener,
        realtime_client=realtime_client,
    )

    # Simulated receive loop
    result = orchestrator.handle_next_realtime_event()

    # The exception should be caught, session closed, listening resumed
    assert result is None
    assert orchestrator.last_error == "Connection lost"
    realtime_client.close_session.assert_called_once()
    wake_word_listener.start.assert_called_once()

    # Verify history is recorded
    errors = [r for r in orchestrator.history if r.kind == ConversationRecordKind.ERROR]
    assert len(errors) == 1
    assert "Transport error during receive: Connection lost" in errors[0].payload.get("message", "")


def test_orchestrator_recovers_from_transport_error_during_audio_pump() -> None:
    config = AtlasConfig(
        openai_api_key="test-key",
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        confirm_high_risk=True,
    )
    lifecycle = AtlasLifecycle()
    lifecycle.state = AtlasState.ACTIVE

    wake_word_listener = MagicMock(spec=WakeWordListener)
    wake_word_listener.is_running = False

    realtime_client = MagicMock(spec=RealtimeClient)
    realtime_client.connected = True
    realtime_client.sent_events = []
    realtime_client.session = MagicMock()

    audio_pipeline = MagicMock()
    audio_pipeline.pump_microphone_once.side_effect = RealtimeTransportError("Socket write failed")

    orchestrator = AtlasConversationOrchestrator(
        config=config,
        lifecycle=lifecycle,
        wake_word_listener=wake_word_listener,
        realtime_client=realtime_client,
        audio_pipeline=audio_pipeline,
    )

    # Simulated audio pump
    result = orchestrator.pump_audio_once()

    assert result is False
    assert orchestrator.last_error == "Socket write failed"
    realtime_client.close_session.assert_called_once()
    wake_word_listener.start.assert_called_once()

    # Verify history is recorded
    errors = [r for r in orchestrator.history if r.kind == ConversationRecordKind.ERROR]
    assert len(errors) == 1
    assert "Transport error during audio: Socket write failed" in errors[0].payload.get(
        "message", ""
    )
