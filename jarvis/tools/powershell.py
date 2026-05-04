from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from jarvis.safety.risk import RiskLevel
from jarvis.tools.base import BaseTool
from jarvis.tools.schemas import ToolResult


class PowerShellTool(BaseTool):
    name: ClassVar[str] = "powershell.disabled"
    description: ClassVar[str] = (
        "Disabled placeholder. Arbitrary PowerShell execution is not available."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.HIGH
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "Command text. This branch never executes it.",
            }
        },
        "required": ["command"],
        "additionalProperties": False,
    }

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        _ = args
        return ToolResult(
            success=False,
            message="PowerShell execution is disabled in this branch.",
            error="PowerShell tool is disabled.",
        )
