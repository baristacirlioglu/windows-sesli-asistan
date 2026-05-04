from __future__ import annotations

from datetime import UTC, datetime

from jarvis.app.config import JarvisConfig
from jarvis.app.lifecycle import JarvisLifecycle, JarvisState
from jarvis.audio.wake_word import MockWakeWordProvider, WakeWordEvent, WakeWordListener


class FakeClock:
    def __init__(self, current: float = 100.0) -> None:
        self.current = current

    def __call__(self) -> float:
        return self.current

    def advance(self, seconds: float) -> None:
        self.current += seconds


def make_config(
    *,
    cooldown_seconds: float = 2.0,
    confidence_threshold: float = 0.5,
) -> JarvisConfig:
    return JarvisConfig(
        openai_api_key=None,
        model="gpt-realtime",
        wake_word="hey jarvis",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=cooldown_seconds,
        wake_word_confidence_threshold=confidence_threshold,
        log_level="INFO",
        confirm_high_risk=True,
    )


def make_event(confidence: float = 1.0) -> WakeWordEvent:
    return WakeWordEvent(
        phrase="Hey Jarvis",
        confidence=confidence,
        timestamp=datetime.now(UTC),
        provider="mock",
    )


def test_mock_wake_word_provider_start_stop() -> None:
    provider = MockWakeWordProvider()

    provider.start()
    assert provider.is_running

    provider.stop()
    assert not provider.is_running


def test_mock_wake_word_provider_manual_trigger_emits_event() -> None:
    provider = MockWakeWordProvider(wake_word="hey jarvis")
    events: list[WakeWordEvent] = []
    provider.listen(events.append)
    provider.start()

    event = provider.trigger(confidence=0.9)

    assert event is not None
    assert events == [event]
    assert event.phrase == "hey jarvis"
    assert event.confidence == 0.9
    assert event.provider == "mock"


def test_wake_word_listener_calls_callback_when_event_is_accepted() -> None:
    provider = MockWakeWordProvider()
    lifecycle = JarvisLifecycle()
    listener = WakeWordListener(
        config=make_config(),
        provider=provider,
        lifecycle=lifecycle,
        clock=FakeClock(),
    )
    events: list[WakeWordEvent] = []
    listener.listen(events.append)

    assert listener.start()
    provider.trigger(phrase="Hey Jarvis", confidence=0.8)

    assert len(events) == 1
    assert lifecycle.state is JarvisState.ACTIVE


def test_wake_word_listener_blocks_duplicate_trigger_during_cooldown() -> None:
    provider = MockWakeWordProvider()
    clock = FakeClock()
    listener = WakeWordListener(
        config=make_config(cooldown_seconds=2.0),
        provider=provider,
        lifecycle=JarvisLifecycle(),
        clock=clock,
    )
    events: list[WakeWordEvent] = []
    listener.listen(events.append)
    listener.start()

    provider.trigger(phrase="hey jarvis", confidence=0.8)
    provider.trigger(phrase="hey jarvis", confidence=0.8)
    clock.advance(2.1)
    provider.trigger(phrase="hey jarvis", confidence=0.8)

    assert len(events) == 2


def test_lifecycle_idle_wake_word_moves_to_active() -> None:
    lifecycle = JarvisLifecycle()

    state = lifecycle.wake_word_detected(make_event())

    assert state is JarvisState.ACTIVE


def test_lifecycle_active_wake_word_keeps_state_active() -> None:
    lifecycle = JarvisLifecycle()
    lifecycle.wake_word_detected(make_event())

    state = lifecycle.wake_word_detected(make_event())

    assert state is JarvisState.ACTIVE


def test_lifecycle_shutting_down_ignores_wake_word() -> None:
    lifecycle = JarvisLifecycle()
    lifecycle.shutdown()

    state = lifecycle.wake_word_detected(make_event())

    assert state is JarvisState.SHUTTING_DOWN


def test_wake_word_listener_ignores_event_below_confidence_threshold() -> None:
    provider = MockWakeWordProvider()
    lifecycle = JarvisLifecycle()
    listener = WakeWordListener(
        config=make_config(confidence_threshold=0.8),
        provider=provider,
        lifecycle=lifecycle,
        clock=FakeClock(),
    )
    events: list[WakeWordEvent] = []
    listener.listen(events.append)
    listener.start()

    provider.trigger(phrase="hey jarvis", confidence=0.3)

    assert events == []
    assert lifecycle.state is JarvisState.LISTENING
