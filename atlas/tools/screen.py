from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult


class ScreenTool(BaseTool):
    name: ClassVar[str] = "screen.placeholder"
    description: ClassVar[str] = (
        "Safe placeholder for future screen inspection and control adapter boundaries. "
        "No real screenshot, OCR, click, type, or hotkey capability exists."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.MEDIUM
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["describe_screen", "screenshot", "click", "type_text", "hotkey"],
                "description": (
                    "Future screen action name. Passive actions are placeholders; "
                    "control actions are high risk and disabled."
                ),
            },
            "target": {
                "type": "string",
                "description": "Future target selector or natural-language target.",
            },
            "text": {
                "type": "string",
                "description": "Future text input payload for type_text.",
            },
        },
        "required": ["action"],
        "additionalProperties": False,
    }
    CONTROL_ACTIONS: ClassVar[set[str]] = {"click", "type_text", "hotkey"}
    PASSIVE_ACTIONS: ClassVar[set[str]] = {"describe_screen", "screenshot"}

    def get_risk_level(self, args: Mapping[str, Any] | None = None) -> RiskLevel:
        action = str((args or {}).get("action", "")).strip().casefold()
        if action in self.CONTROL_ACTIONS:
            return RiskLevel.HIGH
        return RiskLevel.MEDIUM

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        action = str(args.get("action", "")).strip().casefold()
        if not action:
            return ToolResult(
                success=False,
                message="Ekran islemi belirtilmedi.",
                error="Missing action.",
                data={"tool_name": self.name, "implemented": False},
            )

        if action not in self.PASSIVE_ACTIONS | self.CONTROL_ACTIONS:
            return ToolResult(
                success=False,
                message="Desteklenmeyen ekran islemi.",
                error=f"Unsupported action: {action}",
                data={
                    "tool_name": self.name,
                    "requested_action": action,
                    "implemented": False,
                    "allowed_actions": sorted(self.PASSIVE_ACTIONS | self.CONTROL_ACTIONS),
                },
            )

        if action in self.CONTROL_ACTIONS:
            return ToolResult(
                success=False,
                message="Ekran kontrolu bu surumde aktif degil. Bu islem yuksek risk tasiyor.",
                error="Screen control actions are disabled.",
                data={
                    "tool_name": self.name,
                    "requested_action": action,
                    "implemented": False,
                    "real_screen_access_enabled": False,
                    "adapter_boundary": "future_screen_control_adapter",
                    "requires_confirmation_for_control": False,
                },
            )

        return ToolResult(
            success=False,
            message="Ekran gozleme bu surumde aktif degil. Gercek ekran erisimi yok.",
            error="Screen passive actions are not implemented.",
            data={
                "tool_name": self.name,
                "requested_action": action,
                "implemented": False,
                "real_screen_access_enabled": False,
                "adapter_boundary": "future_screen_inspection_adapter",
                "requires_confirmation_for_control": False,
            },
        )
