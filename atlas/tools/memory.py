from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from atlas.memory.service import (
    AtlasMemory,
    InvalidMemoryPreferenceError,
    MemoryDisabledError,
    MemoryError,
)
from atlas.safety.masking import content_preview, sanitize_text
from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult
from atlas.ui.memory import HeadlessMemoryUI

HIGH_RISK_MEMORY_ACTIONS = {
    "delete_preference",
    "clear_preferences",
    "clear_command_history",
    "delete_conversation_summary",
    "clear_conversation_summaries",
    "delete_all",
    "disable",
}
MEDIUM_RISK_MEMORY_ACTIONS = {"set_preference", "enable"}


class MemoryTool(BaseTool):
    name: ClassVar[str] = "memory.manage"
    description: ClassVar[str] = (
        "View, update, delete, enable, or disable Atlas personalization memory."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.LOW
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": [
                    "status",
                    "view",
                    "set_preference",
                    "delete_preference",
                    "clear_preferences",
                    "clear_command_history",
                    "delete_conversation_summary",
                    "clear_conversation_summaries",
                    "delete_all",
                    "disable",
                    "enable",
                ],
            },
            "key": {"type": "string"},
            "value": {"type": "string"},
            "summary_id": {"type": "integer"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 100},
        },
        "required": ["action"],
        "additionalProperties": False,
    }

    def __init__(self, memory: AtlasMemory, *, ui: HeadlessMemoryUI | None = None) -> None:
        self.memory = memory
        self.ui = ui

    def get_risk_level(self, args: Mapping[str, Any] | None = None) -> RiskLevel:
        action = _action(args or {})
        if action in HIGH_RISK_MEMORY_ACTIONS:
            return RiskLevel.HIGH
        if action in MEDIUM_RISK_MEMORY_ACTIONS:
            return RiskLevel.MEDIUM
        return RiskLevel.LOW

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        action = _action(args)
        try:
            if action == "status":
                return ToolResult(
                    success=True,
                    message="Memory status loaded.",
                    data={"status": self.memory.snapshot(limit=1)["status"]},
                )
            if action == "view":
                snapshot = self.memory.snapshot(limit=_limit(args))
                if self.ui:
                    self.ui.show_memory(snapshot)
                return ToolResult(
                    success=True,
                    message="Memory snapshot loaded.",
                    data={"snapshot": snapshot},
                )
            if action == "set_preference":
                preference = self.memory.set_preference(
                    _required_string(args, "key"),
                    _required_string(args, "value"),
                    source="user",
                )
                return ToolResult(
                    success=True,
                    message="Preference saved.",
                    data={
                        "action": action,
                        "key": preference.key,
                        "value_preview": content_preview(preference.value),
                        "updated_at": preference.updated_at,
                    },
                )
            if action == "delete_preference":
                key = _required_string(args, "key")
                deleted = self.memory.delete_preference(key)
                if self.ui:
                    self.ui.mark_deleted(f"preference:{key}", "deleted" if deleted else "missing")
                return ToolResult(
                    success=True,
                    message="Preference delete applied.",
                    data={"action": action, "key": sanitize_text(key), "deleted": deleted},
                )
            if action == "clear_preferences":
                deleted_count = self.memory.clear_preferences()
                if self.ui:
                    self.ui.mark_deleted("preferences", "cleared")
                return _deleted_count_result(action, deleted_count)
            if action == "clear_command_history":
                deleted_count = self.memory.clear_command_history()
                if self.ui:
                    self.ui.mark_deleted("command_history", "cleared")
                return _deleted_count_result(action, deleted_count)
            if action == "delete_conversation_summary":
                summary_id = _required_int(args, "summary_id")
                deleted = self.memory.delete_conversation_summary(summary_id)
                if self.ui:
                    self.ui.mark_deleted(f"conversation_summary:{summary_id}", "deleted")
                return ToolResult(
                    success=True,
                    message="Conversation summary delete applied.",
                    data={"action": action, "summary_id": summary_id, "deleted": deleted},
                )
            if action == "clear_conversation_summaries":
                deleted_count = self.memory.clear_conversation_summaries()
                if self.ui:
                    self.ui.mark_deleted("conversation_summaries", "cleared")
                return _deleted_count_result(action, deleted_count)
            if action == "delete_all":
                deleted_counts = self.memory.clear_all_user_memory()
                if self.ui:
                    self.ui.mark_deleted("all_user_memory", "cleared")
                return ToolResult(
                    success=True,
                    message="All user memory delete applied.",
                    data={"action": action, "deleted_counts": deleted_counts},
                )
            if action == "disable":
                status = self.memory.set_enabled(False)
                if self.ui:
                    self.ui.set_memory_enabled(status.effective_enabled)
                return ToolResult(
                    success=True,
                    message="Memory disabled.",
                    data={"action": action, "status": status.__dict__},
                )
            if action == "enable":
                status = self.memory.set_enabled(True)
                if self.ui:
                    self.ui.set_memory_enabled(status.effective_enabled)
                return ToolResult(
                    success=True,
                    message="Memory enabled.",
                    data={"action": action, "status": status.__dict__},
                )
        except (MemoryDisabledError, InvalidMemoryPreferenceError, ValueError) as exc:
            return ToolResult(
                success=False,
                message="Memory action was not applied.",
                error=sanitize_text(str(exc)),
                data={"action": action},
            )
        except MemoryError as exc:
            return ToolResult(
                success=False,
                message="Memory action failed.",
                error=sanitize_text(str(exc)),
                data={"action": action},
            )

        return ToolResult(
            success=False,
            message="Unknown memory action.",
            error=f"Unsupported memory action: {sanitize_text(action)}",
            data={"action": action},
        )


def _action(args: Mapping[str, Any]) -> str:
    value = args.get("action", "status")
    return value.strip().casefold() if isinstance(value, str) else "status"


def _limit(args: Mapping[str, Any]) -> int:
    value = args.get("limit", 20)
    try:
        return max(1, min(int(value), 100))
    except (TypeError, ValueError):
        return 20


def _required_string(args: Mapping[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} is required.")
    return value.strip()


def _required_int(args: Mapping[str, Any], key: str) -> int:
    value = args.get(key)
    if isinstance(value, bool):
        raise ValueError(f"{key} must be an integer.")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{key} must be an integer.") from exc


def _deleted_count_result(action: str, deleted_count: int) -> ToolResult:
    return ToolResult(
        success=True,
        message="Memory delete applied.",
        data={"action": action, "deleted_count": deleted_count},
    )
