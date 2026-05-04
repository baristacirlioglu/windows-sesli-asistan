from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from jarvis.realtime.tool_bridge import ToolBridge
from jarvis.safety.confirmation import ConfirmationManager
from jarvis.safety.policies import SafetyPolicy
from jarvis.safety.risk import RiskLevel
from jarvis.tools.base import BaseTool
from jarvis.tools.registry import ToolRegistry
from jarvis.tools.schemas import ToolResult


class LowRiskTool(BaseTool):
    name: ClassVar[str] = "test.low"
    description: ClassVar[str] = "Low risk test tool."
    risk_level: ClassVar[RiskLevel] = RiskLevel.LOW
    input_schema: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}}

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        _ = args
        return ToolResult(success=True, message="ok")


class HighRiskTool(BaseTool):
    name: ClassVar[str] = "test.high"
    description: ClassVar[str] = "High risk test tool."
    risk_level: ClassVar[RiskLevel] = RiskLevel.HIGH
    input_schema: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}}

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        _ = args
        return ToolResult(success=True, message="should not run before confirmation")


def test_low_risk_tool_runs_without_confirmation() -> None:
    registry = ToolRegistry([LowRiskTool()])
    confirmation_manager = ConfirmationManager()
    bridge = ToolBridge(registry, SafetyPolicy(), confirmation_manager)

    result = bridge.handle_tool_call({"name": "test.low", "arguments": {}})

    assert result.success
    assert result.pending_confirmation_id is None
    assert confirmation_manager.list_pending() == []


def test_high_risk_tool_does_not_run_without_confirmation() -> None:
    registry = ToolRegistry([HighRiskTool()])
    confirmation_manager = ConfirmationManager()
    bridge = ToolBridge(registry, SafetyPolicy(), confirmation_manager)

    result = bridge.handle_tool_call({"name": "test.high", "arguments": {}})

    assert not result.success
    assert result.pending_confirmation_id is not None
    assert len(confirmation_manager.list_pending()) == 1
