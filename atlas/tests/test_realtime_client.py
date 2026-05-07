from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from atlas.app.config import AtlasConfig
from atlas.realtime.client import FakeRealtimeTransport, RealtimeClient
from atlas.realtime.session import RealtimeSessionState
from atlas.realtime.tool_bridge import ToolBridge
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.policies import SafetyPolicy
from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.registry import ToolRegistry
from atlas.tools.schemas import ToolResult


class RealtimeTestTool(BaseTool):
    name: ClassVar[str] = "test.low"
    description: ClassVar[str] = "Low risk realtime test tool."
    risk_level: ClassVar[RiskLevel] = RiskLevel.LOW
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"value": {"type": "string"}},
    }

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        return ToolResult(success=True, message="ok", data={"value": args.get("value")})


def make_config(openai_api_key: str | None = None) -> AtlasConfig:
    return AtlasConfig(
        openai_api_key=openai_api_key,
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        confirm_high_risk=True,
    )


def make_client(
    transport: FakeRealtimeTransport | None = None,
) -> tuple[RealtimeClient, FakeRealtimeTransport]:
    registry = ToolRegistry([RealtimeTestTool()])
    active_transport = transport or FakeRealtimeTransport()
    bridge = ToolBridge(registry, SafetyPolicy(), ConfirmationManager())
    client = RealtimeClient(
        make_config(),
        registry=registry,
        tool_bridge=bridge,
        transport=active_transport,
    )
    return client, active_transport


def test_client_without_api_key_uses_fake_transport_and_does_not_crash() -> None:
    client = RealtimeClient(make_config(openai_api_key=None))

    session = client.connect(force_real_transport=True)

    assert isinstance(client.transport, FakeRealtimeTransport)
    assert session.state is RealtimeSessionState.CONFIGURED


def test_client_processes_session_created_event() -> None:
    transport = FakeRealtimeTransport(
        incoming_events=[{"type": "session.created", "session": {"id": "sess_123"}}]
    )
    client, _ = make_client(transport)
    session = client.connect()

    event = client.handle_next_event()

    assert event is not None
    assert event.type == "session.created"
    assert session.session_id == "sess_123"


def test_client_sends_session_update_with_instructions_and_tool_schemas() -> None:
    client, transport = make_client()

    client.connect()

    session_update = transport.sent_events[0]
    assert session_update["type"] == "session.update"
    assert session_update["session"]["type"] == "realtime"
    assert session_update["session"]["model"] == "gpt-realtime-mini"
    assert "Sen Atlas" in session_update["session"]["instructions"]
    assert session_update["session"]["tools"][0]["name"] == "test_low"
    assert session_update["session"]["output_modalities"] == ["audio"]
    assert session_update["session"]["audio"]["input"]["format"]["rate"] == 24000
    assert session_update["session"]["audio"]["input"]["turn_detection"] == {
        "type": "server_vad",
        "threshold": 0.5,
        "prefix_padding_ms": 150,
        "silence_duration_ms": 300,
        "create_response": True,
        "interrupt_response": False,
    }
    assert session_update["session"]["audio"]["input"]["transcription"]["language"] == "tr"
    assert session_update["session"]["audio"]["output"]["voice"] == "marin"


def test_client_send_user_text_sends_message_and_response_create() -> None:
    client, transport = make_client()
    client.connect()

    client.send_user_text("Merhaba Atlas")

    message_event = transport.sent_events[1]
    response_event = transport.sent_events[2]
    assert message_event["type"] == "conversation.item.create"
    assert message_event["item"]["role"] == "user"
    assert message_event["item"]["content"][0]["text"] == "Merhaba Atlas"
    assert response_event["type"] == "response.create"
    assert response_event["response"]["output_modalities"] == ["audio"]


def test_client_disconnect_is_idempotent() -> None:
    client, transport = make_client()
    session = client.connect()

    client.disconnect()
    client.disconnect()

    assert not transport.is_connected
    assert session.state is RealtimeSessionState.CLOSED
