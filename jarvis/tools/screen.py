from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from jarvis.safety.risk import RiskLevel
from jarvis.tools.base import BaseTool
from jarvis.tools.schemas import ToolResult


class ScreenTool(BaseTool):
    name: ClassVar[str] = "screen.placeholder"
    description: ClassVar[str] = "Placeholder for future screen inspection or control."
    risk_level: ClassVar[RiskLevel] = RiskLevel.MEDIUM
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "Future screen action name.",
            }
        },
        "required": ["action"],
        "additionalProperties": False,
    }

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        return ToolResult(
            success=False,
            message="Screen tool is a placeholder in this branch.",
            error="Screen actions are not implemented.",
            data={"requested_action": args.get("action")},
        )
