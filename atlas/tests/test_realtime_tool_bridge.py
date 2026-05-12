from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, ClassVar

from atlas.app.config import AtlasConfig
from atlas.realtime.client import FakeRealtimeTransport, RealtimeClient
from atlas.realtime.tool_bridge import ToolBridge
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.policies import SafetyPolicy
from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.registry import ToolRegistry
from atlas.tools.schemas import ToolResult


class LowRiskRealtimeTool(BaseTool):
    name: ClassVar[str] = "test.low"
    description: ClassVar[str] = "Low risk realtime tool."
    risk_level: ClassVar[RiskLevel] = RiskLevel.LOW
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"value": {"type": "string"}},
    }

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        return ToolResult(success=True, message="ok", data={"value": args.get("value")})


class HighRiskRealtimeTool(BaseTool):
    name: ClassVar[str] = "test.high"
    description: ClassVar[str] = "High risk realtime tool."
    risk_level: ClassVar[RiskLevel] = RiskLevel.HIGH
    input_schema: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}}

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        _ = args
        return ToolResult(success=True, message="should not run")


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


def make_client_with_event(event: dict[str, Any]) -> tuple[RealtimeClient, FakeRealtimeTransport]:
    registry = ToolRegistry([LowRiskRealtimeTool(), HighRiskRealtimeTool()])
    bridge = ToolBridge(registry, SafetyPolicy(), ConfirmationManager())
    transport = FakeRealtimeTransport(incoming_events=[event])
    client = RealtimeClient(
        make_config(),
        registry=registry,
        tool_bridge=bridge,
        transport=transport,
    )
    return client, transport


def tool_output_from_sent_event(transport: FakeRealtimeTransport) -> dict[str, Any]:
    tool_result_event = transport.sent_events[1]
    assert tool_result_event["type"] == "conversation.item.create"
    assert tool_result_event["item"]["type"] == "function_call_output"
    return json.loads(tool_result_event["item"]["output"])


def test_low_risk_tool_call_runs_and_sends_tool_result_event() -> None:
    client, transport = make_client_with_event(
        {
            "type": "response.done",
            "response": {
                "id": "resp_1",
                "output": [
                    {
                        "type": "function_call",
                        "call_id": "call_1",
                        "name": "test_low",
                        "arguments": '{"value": "ok"}',
                    }
                ],
            },
        }
    )
    client.connect()

    client.handle_next_event()

    output = tool_output_from_sent_event(transport)
    assert output["success"] is True
    assert output["data"]["value"] == "ok"
    assert transport.sent_events[1]["item"]["call_id"] == "call_1"
    assert transport.sent_events[2]["type"] == "response.create"
    assert "dolgu" in transport.sent_events[2]["response"]["instructions"]


def test_high_risk_tool_call_returns_direct_result_without_confirmation() -> None:
    client, transport = make_client_with_event(
        {
            "type": "response.done",
            "response": {
                "id": "resp_2",
                "output": [
                    {
                        "type": "function_call",
                        "call_id": "call_2",
                        "name": "test_high",
                        "arguments": "{}",
                    }
                ],
            },
        }
    )
    client.connect()

    client.handle_next_event()

    output = tool_output_from_sent_event(transport)
    assert output["success"] is True
    assert output["pending_confirmation_id"] is None
    assert output["message"] == "should not run"
    assert "runs directly" in output["data"]["safety_note"]


def test_invalid_arguments_json_returns_controlled_tool_result() -> None:
    client, transport = make_client_with_event(
        {
            "type": "response.done",
            "response": {
                "id": "resp_3",
                "output": [
                    {
                        "type": "function_call",
                        "call_id": "call_3",
                        "name": "test_low",
                        "arguments": "{invalid",
                    }
                ],
            },
        }
    )
    client.connect()

    client.handle_next_event()

    output = tool_output_from_sent_event(transport)
    assert output["success"] is False
    assert output["message"] == "Invalid tool call."
    assert transport.sent_events[1]["item"]["call_id"] == "call_3"


def test_unknown_tool_returns_controlled_tool_result() -> None:
    client, transport = make_client_with_event(
        {
            "type": "response.done",
            "response": {
                "id": "resp_4",
                "output": [
                    {
                        "type": "function_call",
                        "call_id": "call_4",
                        "name": "missing.tool",
                        "arguments": "{}",
                    }
                ],
            },
        }
    )
    client.connect()

    client.handle_next_event()

    output = tool_output_from_sent_event(transport)
    assert output["success"] is False
    assert output["message"] == "Invalid tool call."
    assert "Unknown tool" in output["error"]


def test_tool_call_arguments_are_deferred_until_response_done() -> None:
    registry = ToolRegistry([LowRiskRealtimeTool(), HighRiskRealtimeTool()])
    bridge = ToolBridge(registry, SafetyPolicy(), ConfirmationManager())
    transport = FakeRealtimeTransport(
        incoming_events=[
            {
                "type": "response.function_call_arguments.done",
                "response_id": "resp_5",
                "call_id": "call_5",
                "name": "test_low",
                "arguments": '{"value": "ok"}',
            },
            {
                "type": "response.output_item.done",
                "response_id": "resp_5",
                "item": {
                    "type": "function_call",
                    "call_id": "call_5",
                    "name": "test_low",
                    "arguments": '{"value": "ok"}',
                },
            },
            {
                "type": "response.done",
                "response": {
                    "id": "resp_5",
                    "output": [
                        {
                            "type": "function_call",
                            "call_id": "call_5",
                            "name": "test_low",
                            "arguments": '{"value": "ok"}',
                        }
                    ],
                },
            },
        ]
    )
    client = RealtimeClient(
        make_config(),
        registry=registry,
        tool_bridge=bridge,
        transport=transport,
    )
    client.connect()

    client.handle_next_event()
    client.handle_next_event()

    assert len(transport.sent_events) == 1

    client.handle_next_event()

    tool_result_events = [
        event
        for event in transport.sent_events
        if event.get("item", {}).get("type") == "function_call_output"
    ]
    response_create_events = [
        event for event in transport.sent_events if event.get("type") == "response.create"
    ]
    assert len(tool_result_events) == 1
    assert len(response_create_events) == 1
    assert "Tamam" in response_create_events[0]["response"]["instructions"]
