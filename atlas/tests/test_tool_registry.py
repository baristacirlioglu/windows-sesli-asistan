from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

import pytest

from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.registry import ToolRegistry, UnknownToolError
from atlas.tools.schemas import ToolResult


class DummyTool(BaseTool):
    name: ClassVar[str] = "dummy.tool"
    description: ClassVar[str] = "Dummy test tool."
    risk_level: ClassVar[RiskLevel] = RiskLevel.LOW
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"value": {"type": "string"}},
        "required": ["value"],
    }

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        return ToolResult(success=True, message="ok", data={"value": args.get("value")})


def test_tool_registry_registers_tool() -> None:
    registry = ToolRegistry()
    tool = DummyTool()

    registry.register(tool)

    assert registry.get("dummy.tool") is tool
    assert registry.realtime_schemas()[0]["name"] == "dummy_tool"
    assert registry.resolve_tool_name("dummy_tool") == "dummy.tool"


def test_tool_registry_unknown_tool_raises_controlled_error() -> None:
    registry = ToolRegistry()

    with pytest.raises(UnknownToolError) as error:
        registry.get("missing.tool")

    assert "Unknown tool" in str(error.value)
