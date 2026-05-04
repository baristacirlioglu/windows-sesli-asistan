from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from jarvis.safety.risk import RiskLevel
from jarvis.tools.base import BaseTool
from jarvis.tools.schemas import ToolResult


class WhatsAppTool(BaseTool):
    name: ClassVar[str] = "whatsapp.message"
    description: ClassVar[str] = (
        "Prepare WhatsApp message drafts. Sending is high risk and not implemented."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.HIGH
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["draft_message", "send_message"],
                "description": (
                    "draft_message is a placeholder; send_message requires confirmation."
                ),
            },
            "recipient": {"type": "string"},
            "message": {"type": "string"},
        },
        "required": ["action", "recipient", "message"],
        "additionalProperties": False,
    }

    def get_risk_level(self, args: Mapping[str, Any] | None = None) -> RiskLevel:
        action = str((args or {}).get("action", "")).strip().casefold()
        if action == "send_message":
            return RiskLevel.HIGH
        return RiskLevel.MEDIUM

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        action = str(args.get("action", "")).strip().casefold()
        recipient = str(args.get("recipient", "")).strip()
        message = str(args.get("message", "")).strip()

        if not action:
            return ToolResult(
                success=False, message="WhatsApp action is required.", error="Missing action."
            )

        if action == "draft_message":
            if not recipient or not message:
                return ToolResult(
                    success=False,
                    message="Recipient and message are required for a draft.",
                    error="Missing recipient or message.",
                )
            return ToolResult(
                success=True,
                message="WhatsApp draft prepared. No message was sent.",
                data={"recipient": recipient, "message": message, "sent": False},
            )

        if action == "send_message":
            return ToolResult(
                success=False,
                message="WhatsApp sending is not implemented in this branch.",
                error="send_message remains disabled even after confirmation.",
                data={"recipient": recipient, "sent": False},
            )

        return ToolResult(
            success=False,
            message="Unsupported WhatsApp action.",
            error=f"Unsupported action: {action}",
        )
