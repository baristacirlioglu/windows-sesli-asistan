from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult


class PowerShellTool(BaseTool):
    name: ClassVar[str] = "powershell.disabled"
    description: ClassVar[str] = (
        "Disabled PowerShell adapter boundary. Arbitrary execution is not available. "
        "Future allowlisted commands will require HIGH risk confirmation."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.HIGH
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "command_id": {
                "type": "string",
                "description": (
                    "Future allowlisted command identifier. No ids are enabled in this branch."
                ),
            },
            "command": {
                "type": "string",
                "description": "Command text. This branch never executes it.",
            },
            "arguments": {
                "type": "object",
                "description": "Future structured arguments for allowlisted commands.",
            },
        },
        "required": [],
        "additionalProperties": False,
    }
    ENABLED_COMMAND_IDS: ClassVar[tuple[str, ...]] = ()

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        command = str(args.get("command", "")).strip()
        command_id = str(args.get("command_id", "")).strip()
        return ToolResult(
            success=False,
            message="PowerShell calistirma bu surumde devre disi.",
            error="PowerShell tool is disabled.",
            data={
                "tool_name": self.name,
                "command_id": command_id or None,
                "command_present": bool(command),
                "execution_enabled": False,
                "enabled_command_ids": list(self.ENABLED_COMMAND_IDS),
                "allowlist_required": True,
                "confirmation_required": True,
                "adapter_boundary": "future_powershell_execution_adapter",
                "arbitrary_execution_blocked": True,
            },
        )
