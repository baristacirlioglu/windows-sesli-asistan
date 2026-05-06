from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar
from urllib.parse import urlencode

from atlas.safety.masking import preview_text
from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult


class WhatsAppTool(BaseTool):
    name: ClassVar[str] = "whatsapp.message"
    description: ClassVar[str] = (
        "Prepare WhatsApp message drafts only. Do not use this to open WhatsApp; "
        "for 'WhatsApp ac' or opening the app, use app.launch."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.HIGH
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["draft_message", "send_message"],
                "description": (
                    "draft_message prepares a manual draft only; send_message requires "
                    "confirmation and remains disabled in this branch."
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
                success=False,
                message="WhatsApp islemi belirtilmedi.",
                error="Missing action.",
            )

        if action == "draft_message":
            if not recipient or not message:
                return ToolResult(
                    success=False,
                    message="Alici ve mesaj bilgisi gerekli.",
                    error="Missing recipient or message.",
                    data={
                        "tool_name": self.name,
                        "action": action,
                        "sent": False,
                        "draft_created": False,
                    },
                )
            safe_draft_url = _build_manual_draft_url(recipient=recipient, message="")
            return ToolResult(
                success=True,
                message="WhatsApp taslagi hazirlandi. Gonderilmedi, manuel inceleme gerekiyor.",
                data={
                    "tool_name": self.name,
                    "action": action,
                    "recipient": recipient,
                    "message_preview": _message_preview(message),
                    "message_length": len(message),
                    "draft_url": safe_draft_url,
                    "draft_url_contains_message": False,
                    "draft_created": True,
                    "manual_review_required": True,
                    "sent": False,
                    "real_send_enabled": False,
                },
            )

        if action == "send_message":
            return ToolResult(
                success=False,
                message="WhatsApp gonderimi bu surumde aktif degil.",
                error="send_message remains disabled even after confirmation.",
                data={
                    "tool_name": self.name,
                    "action": action,
                    "recipient": recipient,
                    "message_preview": _message_preview(message),
                    "message_length": len(message),
                    "sent": False,
                    "real_send_enabled": False,
                    "adapter_boundary": "future_whatsapp_sender",
                },
            )

        return ToolResult(
            success=False,
            message="Desteklenmeyen WhatsApp islemi.",
            error=f"Unsupported action: {action}",
            data={"tool_name": self.name, "action": action, "sent": False},
        )


def _message_preview(message: str, limit: int = 80) -> str:
    return preview_text(message, limit=limit)


def _build_manual_draft_url(*, recipient: str, message: str) -> str:
    phone_number = "".join(character for character in recipient if character.isdigit())
    query = urlencode({"text": message})
    looks_like_phone = len(phone_number) >= 7 and all(
        character.isdigit() or character in "+()- ." for character in recipient
    )
    if looks_like_phone:
        return f"https://wa.me/{phone_number}?{query}"
    return f"https://web.whatsapp.com/send?{query}"
