from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, ClassVar

from atlas.app.config import AtlasConfig
from atlas.app.lifecycle import AtlasLifecycle, AtlasState
from atlas.app.main import _parse_args, _should_preconnect_realtime
from atlas.app.orchestration import AtlasConversationOrchestrator, ConversationRecordKind
from atlas.audio.microphone import FakeMicrophoneInput
from atlas.audio.pipeline import AudioPipeline
from atlas.audio.speaker import FakeSpeakerOutput
from atlas.audio.wake_word import MockWakeWordProvider, WakeWordEvent, WakeWordListener
from atlas.realtime.client import FakeRealtimeTransport, RealtimeClient, RealtimeTransportError
from atlas.realtime.tool_bridge import ToolBridge
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.policies import SafetyPolicy
from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.registry import ToolRegistry
from atlas.tools.schemas import ToolResult


class Phase21BTestTool(BaseTool):
    name: ClassVar[str] = "test.low"
    description: ClassVar[str] = "Low risk Phase 21B test tool."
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


class CountingFakeTransport(FakeRealtimeTransport):
    def __init__(self) -> None:
        super().__init__()
        self.connect_count = 0
        self.close_count = 0

    def connect(self) -> None:
        self.connect_count += 1
        super().connect()

    def close(self) -> None:
        self.close_count += 1
        super().close()


class FailingReceiveTransport(CountingFakeTransport):
    def receive_event(self) -> dict[str, Any] | None:
        raise RealtimeTransportError("Connection lost")


def make_config(**overrides: object) -> AtlasConfig:
    config = AtlasConfig(
        openai_api_key=None,
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        confirm_high_risk=True,
    )
    return replace(config, **overrides)


def make_runtime(
    *,
    config: AtlasConfig | None = None,
    transport: FakeRealtimeTransport | None = None,
    clock: FakeClock | None = None,
) -> tuple[
    AtlasConversationOrchestrator,
    MockWakeWordProvider,
    WakeWordListener,
    AtlasLifecycle,
    RealtimeClient,
    FakeRealtimeTransport,
    AudioPipeline,
]:
    active_config = config or make_config()
    lifecycle = AtlasLifecycle()
    provider = MockWakeWordProvider(wake_word=active_config.wake_word)
    listener = WakeWordListener(config=active_config, provider=provider, lifecycle=lifecycle)
    registry = ToolRegistry([Phase21BTestTool()])
    bridge = ToolBridge(registry, SafetyPolicy(), ConfirmationManager())
    active_transport = transport or CountingFakeTransport()
    client = RealtimeClient(
        active_config,
        registry=registry,
        tool_bridge=bridge,
        transport=active_transport,
    )
    pipeline = AudioPipeline(
        microphone=FakeMicrophoneInput(),
        speaker=FakeSpeakerOutput(),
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
    return orchestrator, provider, listener, lifecycle, client, active_transport, pipeline


def test_wake_word_mode_does_not_preconnect_realtime_while_idle() -> None:
    config = make_config(
        openai_api_key="local-test-key",
        realtime_enabled=True,
        realtime_mock_mode=False,
        realtime_preconnect=True,
        voice_input_mode="wake_word",
    )
    transport = CountingFakeTransport()
    orchestrator, _, listener, lifecycle, _, _, _ = make_runtime(
        config=config,
        transport=transport,
    )

    assert _should_preconnect_realtime(_parse_args([]), config) is False
    assert orchestrator.start() is True

    assert lifecycle.state is AtlasState.LISTENING
    assert listener.is_running is True
    assert transport.connect_count == 0
    assert transport.sent_events == []


def test_wake_word_session_is_bounded_by_idle_timeout_and_returns_to_listening() -> None:
    clock = FakeClock()
    config = make_config(realtime_wake_session_idle_timeout_seconds=1.0)
    transport = CountingFakeTransport()
    orchestrator, provider, listener, lifecycle, client, _, pipeline = make_runtime(
        config=config,
        transport=transport,
        clock=clock,
    )

    assert orchestrator.start() is True
    provider.trigger()

    assert lifecycle.state is AtlasState.ACTIVE
    assert client.connected is True
    assert pipeline.is_running is True
    assert listener.is_running is False
    assert transport.connect_count == 1

    duplicate = WakeWordEvent(
        phrase="hey atlas",
        confidence=1.0,
        timestamp=datetime.now(UTC),
        provider="mock",
    )
    assert orchestrator.handle_wake_word(duplicate) is False
    assert transport.connect_count == 1
    assert _record_kinds(orchestrator).count(ConversationRecordKind.SESSION_STARTED) == 1

    clock.advance(0.5)
    assert orchestrator.expire_idle_active_session() is False

    clock.advance(0.6)
    assert orchestrator.expire_idle_active_session() is True

    assert lifecycle.state is AtlasState.LISTENING
    assert client.connected is False
    assert pipeline.is_running is False
    assert listener.is_running is True
    assert ConversationRecordKind.SESSION_TIMEOUT in _record_kinds(orchestrator)
    assert ConversationRecordKind.SESSION_CLOSED in _record_kinds(orchestrator)

    provider.trigger()

    assert lifecycle.state is AtlasState.ACTIVE
    assert client.connected is True
    assert transport.connect_count == 2


def test_recoverable_transport_error_closes_session_without_idle_reconnect() -> None:
    config = make_config(realtime_reconnect_max_attempts=1)
    transport = FailingReceiveTransport()
    orchestrator, provider, listener, lifecycle, client, _, pipeline = make_runtime(
        config=config,
        transport=transport,
    )

    assert orchestrator.start() is True
    provider.trigger()

    event = orchestrator.handle_next_realtime_event()

    assert event is None
    assert lifecycle.state is AtlasState.LISTENING
    assert client.connected is False
    assert pipeline.is_running is False
    assert listener.is_running is True
    assert transport.connect_count == 1
    assert transport.close_count == 1
    assert orchestrator.last_error == "Connection lost"


def _record_kinds(orchestrator: AtlasConversationOrchestrator) -> list[ConversationRecordKind]:
    return [record.kind for record in orchestrator.history]
