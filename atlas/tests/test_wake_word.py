from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from atlas.app.config import AtlasConfig
from atlas.app.lifecycle import AtlasLifecycle, AtlasState
from atlas.audio.microphone import AudioFrame, FakeMicrophoneInput
from atlas.audio.wake_word import (
    FallbackWakeWordProvider,
    MockWakeWordProvider,
    OptionalOpenWakeWordProvider,
    VoskWakeWordProvider,
    WakeWordEvent,
    WakeWordListener,
    WindowsSpeechWakeWordProvider,
    create_wake_word_provider,
)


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
) -> AtlasConfig:
    return AtlasConfig(
        openai_api_key=None,
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=cooldown_seconds,
        wake_word_confidence_threshold=confidence_threshold,
        log_level="INFO",
        confirm_high_risk=True,
    )


def make_event(confidence: float = 1.0) -> WakeWordEvent:
    return WakeWordEvent(
        phrase="Hey Atlas",
        confidence=confidence,
        timestamp=datetime.now(UTC),
        provider="mock",
    )


def make_openwakeword_frame(payload: bytes | None = None) -> AudioFrame:
    return AudioFrame(
        data=payload or b"\0\0" * 1280,
        sample_rate=16000,
        channels=1,
        sample_width=2,
    )


class FakeOpenWakeWordModel:
    def __init__(self, predictions: list[dict[str, float]]) -> None:
        self.predictions = predictions
        self.seen_samples: list[Any] = []

    def predict(self, samples: object) -> dict[str, float]:
        self.seen_samples.append(samples)
        if not self.predictions:
            return {"hey_atlas": 0.0}
        return self.predictions.pop(0)


class FailingWakeWordProvider:
    provider_name = "failing"

    @property
    def is_running(self) -> bool:
        return False

    def start(self) -> None:
        raise RuntimeError("audio device unavailable")

    def stop(self) -> None:
        return

    def listen(self, callback) -> None:
        self.callback = callback


class FakeVoskRecognizer:
    def __init__(self, partial_result: str) -> None:
        self.partial_result = partial_result
        self.seen_audio: list[bytes] = []
        self.reset_count = 0

    def AcceptWaveform(self, data: bytes) -> bool:
        self.seen_audio.append(data)
        return False

    def PartialResult(self) -> str:
        return self.partial_result

    def Result(self) -> str:
        return self.partial_result

    def SetWords(self, enabled: bool) -> None:
        self.words_enabled = enabled

    def Reset(self) -> None:
        self.reset_count += 1


def create_fake_openwakeword_provider(
    model_path: Path,
    predictions: list[dict[str, float]],
    microphone: FakeMicrophoneInput,
    *,
    inference_threshold: float = 0.5,
) -> tuple[OptionalOpenWakeWordProvider, list[FakeOpenWakeWordModel]]:
    models: list[FakeOpenWakeWordModel] = []

    def model_factory(**kwargs: object) -> FakeOpenWakeWordModel:
        model = FakeOpenWakeWordModel(predictions=list(predictions))
        model.kwargs = kwargs
        models.append(model)
        return model

    provider = OptionalOpenWakeWordProvider(
        "hey atlas",
        model_path=model_path,
        inference_threshold=inference_threshold,
        inference_framework="onnx",
        microphone=microphone,
        model_factory=model_factory,
        auto_listen=False,
    )
    return provider, models


def test_mock_wake_word_provider_start_stop() -> None:
    provider = MockWakeWordProvider()

    provider.start()
    assert provider.is_running

    provider.stop()
    assert not provider.is_running


def test_mock_wake_word_provider_manual_trigger_emits_event() -> None:
    provider = MockWakeWordProvider(wake_word="hey atlas")
    events: list[WakeWordEvent] = []
    provider.listen(events.append)
    provider.start()

    event = provider.trigger(confidence=0.9)

    assert event is not None
    assert events == [event]
    assert event.phrase == "hey atlas"
    assert event.confidence == 0.9
    assert event.provider == "mock"


def test_wake_word_listener_calls_callback_when_event_is_accepted() -> None:
    provider = MockWakeWordProvider()
    lifecycle = AtlasLifecycle()
    listener = WakeWordListener(
        config=make_config(),
        provider=provider,
        lifecycle=lifecycle,
        clock=FakeClock(),
    )
    events: list[WakeWordEvent] = []
    listener.listen(events.append)

    assert listener.start()
    provider.trigger(phrase="Hey Atlas", confidence=0.8)

    assert len(events) == 1
    assert lifecycle.state is AtlasState.ACTIVE


def test_wake_word_listener_blocks_duplicate_trigger_during_cooldown() -> None:
    provider = MockWakeWordProvider()
    clock = FakeClock()
    listener = WakeWordListener(
        config=make_config(cooldown_seconds=2.0),
        provider=provider,
        lifecycle=AtlasLifecycle(),
        clock=clock,
    )
    events: list[WakeWordEvent] = []
    listener.listen(events.append)
    listener.start()

    provider.trigger(phrase="hey atlas", confidence=0.8)
    provider.trigger(phrase="hey atlas", confidence=0.8)
    clock.advance(2.1)
    provider.trigger(phrase="hey atlas", confidence=0.8)

    assert len(events) == 2


def test_lifecycle_idle_wake_word_moves_to_active() -> None:
    lifecycle = AtlasLifecycle()

    state = lifecycle.wake_word_detected(make_event())

    assert state is AtlasState.ACTIVE


def test_lifecycle_active_wake_word_keeps_state_active() -> None:
    lifecycle = AtlasLifecycle()
    lifecycle.wake_word_detected(make_event())

    state = lifecycle.wake_word_detected(make_event())

    assert state is AtlasState.ACTIVE


def test_lifecycle_shutting_down_ignores_wake_word() -> None:
    lifecycle = AtlasLifecycle()
    lifecycle.shutdown()

    state = lifecycle.wake_word_detected(make_event())

    assert state is AtlasState.SHUTTING_DOWN


def test_wake_word_listener_ignores_event_below_confidence_threshold() -> None:
    provider = MockWakeWordProvider()
    lifecycle = AtlasLifecycle()
    listener = WakeWordListener(
        config=make_config(confidence_threshold=0.8),
        provider=provider,
        lifecycle=lifecycle,
        clock=FakeClock(),
    )
    events: list[WakeWordEvent] = []
    listener.listen(events.append)
    listener.start()

    provider.trigger(phrase="hey atlas", confidence=0.3)

    assert events == []
    assert lifecycle.state is AtlasState.LISTENING


def test_openwakeword_provider_processes_fake_microphone_frames(tmp_path: Path) -> None:
    model_path = tmp_path / "hey_atlas.onnx"
    model_path.write_bytes(b"fake model")
    microphone = FakeMicrophoneInput(
        [
            make_openwakeword_frame(),
            make_openwakeword_frame(b"\1\0" * 1280),
        ]
    )
    provider, models = create_fake_openwakeword_provider(
        model_path,
        predictions=[{"hey_atlas": 0.2}, {"hey_atlas": 0.91}],
        microphone=microphone,
    )
    events: list[WakeWordEvent] = []
    provider.listen(events.append)

    provider.start()
    processed = provider.process_pending_frames()

    assert processed == 2
    assert len(events) == 1
    assert events[0].phrase == "hey atlas"
    assert events[0].confidence == 0.91
    assert events[0].provider == "openwakeword"
    assert events[0].raw_payload is not None
    assert events[0].raw_payload["model_path"] == str(model_path)
    assert models[0].kwargs["wakeword_models"] == [str(model_path)]
    assert models[0].kwargs["inference_framework"] == "onnx"
    assert len(models[0].seen_samples) == 2


def test_vosk_provider_processes_fake_microphone_phrase(tmp_path: Path) -> None:
    model_path = tmp_path / "vosk-model"
    model_path.mkdir()
    microphone = FakeMicrophoneInput([make_openwakeword_frame()])
    recognizer = FakeVoskRecognizer('{"partial": "hey atlas"}')
    provider = VoskWakeWordProvider(
        "hey atlas",
        model_path=model_path,
        microphone=microphone,
        model_factory=lambda path: {"path": path},
        recognizer_factory=lambda model, sample_rate, grammar: recognizer,
        auto_listen=False,
    )
    events: list[WakeWordEvent] = []
    provider.listen(events.append)

    provider.start()
    processed = provider.process_pending_frames()

    assert processed == 1
    assert len(events) == 1
    assert events[0].phrase == "hey atlas"
    assert events[0].provider == "vosk"
    assert recognizer.reset_count == 1


def test_openwakeword_provider_event_flows_through_listener_lifecycle(tmp_path: Path) -> None:
    model_path = tmp_path / "hey_atlas.onnx"
    model_path.write_bytes(b"fake model")
    microphone = FakeMicrophoneInput([make_openwakeword_frame()])
    provider, _ = create_fake_openwakeword_provider(
        model_path,
        predictions=[{"hey_atlas": 0.83}],
        microphone=microphone,
    )
    lifecycle = AtlasLifecycle()
    listener = WakeWordListener(
        config=make_config(confidence_threshold=0.5),
        provider=provider,
        lifecycle=lifecycle,
        clock=FakeClock(),
    )
    events: list[WakeWordEvent] = []
    listener.listen(events.append)

    assert listener.start()
    provider.process_pending_frames()

    assert len(events) == 1
    assert lifecycle.state is AtlasState.ACTIVE


def test_openwakeword_provider_ignores_incompatible_fake_audio_frame(tmp_path: Path) -> None:
    model_path = tmp_path / "hey_atlas.onnx"
    model_path.write_bytes(b"fake model")
    microphone = FakeMicrophoneInput(
        [
            AudioFrame(
                data=b"\0\0" * 1280,
                sample_rate=24000,
                channels=1,
                sample_width=2,
            )
        ]
    )
    provider, models = create_fake_openwakeword_provider(
        model_path,
        predictions=[{"hey_atlas": 0.99}],
        microphone=microphone,
    )
    events: list[WakeWordEvent] = []
    provider.listen(events.append)

    provider.start()
    processed = provider.process_pending_frames()

    assert processed == 1
    assert events == []
    assert models[0].seen_samples == []


def test_openwakeword_factory_falls_back_to_mock_when_model_path_is_missing() -> None:
    provider = create_wake_word_provider(
        "openwakeword",
        "hey atlas",
        model_path=None,
        allow_mock_fallback=True,
    )

    assert isinstance(provider, MockWakeWordProvider)


def test_openwakeword_factory_falls_back_to_mock_when_model_file_is_missing(
    tmp_path: Path,
) -> None:
    provider = create_wake_word_provider(
        "openwakeword",
        "hey atlas",
        model_path=tmp_path / "missing.onnx",
        allow_mock_fallback=True,
    )

    assert isinstance(provider, MockWakeWordProvider)


def test_windows_speech_factory_uses_mock_fallback_when_allowed() -> None:
    provider = create_wake_word_provider("windows_speech", "hey atlas")

    assert isinstance(provider, FallbackWakeWordProvider)
    assert isinstance(provider.primary, WindowsSpeechWakeWordProvider)
    assert isinstance(provider.fallback, MockWakeWordProvider)


def test_windows_speech_factory_uses_real_voice_provider_when_fallback_disabled() -> None:
    provider = create_wake_word_provider(
        "windows_speech",
        "hey atlas",
        allow_mock_fallback=False,
    )

    assert isinstance(provider, WindowsSpeechWakeWordProvider)
    assert provider.provider_name == "windows_speech"


def test_vosk_factory_falls_back_to_mock_when_model_path_is_missing() -> None:
    provider = create_wake_word_provider(
        "vosk",
        "hey atlas",
        model_path=None,
        allow_mock_fallback=True,
    )

    assert isinstance(provider, MockWakeWordProvider)


def test_fallback_provider_uses_mock_when_primary_audio_start_fails() -> None:
    fallback = MockWakeWordProvider(wake_word="hey atlas")
    provider = FallbackWakeWordProvider(
        primary=FailingWakeWordProvider(),
        fallback=fallback,
    )
    events: list[WakeWordEvent] = []
    provider.listen(events.append)

    provider.start()
    event = provider.trigger(confidence=0.77)

    assert provider.is_running
    assert event is not None
    assert events == [event]
    assert event.provider == "mock"
