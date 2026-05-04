from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.policies import SafetyPolicy
from atlas.tools.registry import ToolRegistry, UnknownToolError
from atlas.tools.schemas import ToolResult

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ToolCallRequest:
    name: str
    arguments: dict[str, Any]
    call_id: str | None = None


class ToolBridge:
    def __init__(
        self,
        registry: ToolRegistry,
        safety_policy: SafetyPolicy,
        confirmation_manager: ConfirmationManager,
    ) -> None:
        self.registry = registry
        self.safety_policy = safety_policy
        self.confirmation_manager = confirmation_manager

    def handle_tool_call(self, event: Mapping[str, Any]) -> ToolResult:
        try:
            request = normalize_tool_call_event(event)
            tool = self.registry.get(request.name)
        except (UnknownToolError, ValueError, json.JSONDecodeError) as exc:
            return ToolResult(success=False, message="Invalid tool call.", error=str(exc))

        risk_level = tool.get_risk_level(request.arguments)
        decision = self.safety_policy.evaluate(risk_level)

        if decision.requires_confirmation:
            pending = self.confirmation_manager.create_pending_action(
                tool_name=tool.name,
                args=request.arguments,
                risk_level=risk_level,
                description=decision.reason,
            )
            return ToolResult(
                success=False,
                message=decision.reason,
                data={
                    "tool_name": tool.name,
                    "risk_level": risk_level.value,
                    "requires_confirmation": True,
                },
                pending_confirmation_id=pending.action_id,
            )

        if not decision.allowed:
            logger.warning(
                "tool_call_blocked",
                extra={"tool_name": tool.name, "risk_level": risk_level.value},
            )
            return ToolResult(
                success=False,
                message=decision.reason,
                error="Blocked by safety policy.",
                data={"tool_name": tool.name, "risk_level": risk_level.value},
            )

        result = self.registry.execute(tool.name, request.arguments)
        if decision.should_explain:
            result.data["safety_note"] = decision.reason
        return result

    def confirm_pending(self, action_id: str) -> ToolResult:
        pending = self.confirmation_manager.confirm(action_id)
        if not pending:
            return ToolResult(
                success=False,
                message="No pending action found.",
                error=f"Unknown pending action: {action_id}",
            )

        result = self.registry.execute(pending.tool_name, pending.args)
        result.data["confirmed_action_id"] = action_id
        return result

    def cancel_pending(self, action_id: str) -> ToolResult:
        pending = self.confirmation_manager.cancel(action_id)
        if not pending:
            return ToolResult(
                success=False,
                message="No pending action found.",
                error=f"Unknown pending action: {action_id}",
            )
        return ToolResult(
            success=True,
            message="Pending action cancelled.",
            data={"cancelled_action_id": action_id, "tool_name": pending.tool_name},
        )


def normalize_tool_call_event(event: Mapping[str, Any]) -> ToolCallRequest:
    payload = _extract_tool_call_payload(event)
    if not isinstance(payload, Mapping):
        raise ValueError("Tool call payload must be an object.")

    name = payload.get("name") or payload.get("tool_name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Tool call name is required.")

    raw_arguments = payload.get("arguments", payload.get("args", {}))
    call_id = payload.get("call_id") or payload.get("id")
    return ToolCallRequest(
        name=name.strip(),
        arguments=_decode_arguments(raw_arguments),
        call_id=call_id if isinstance(call_id, str) and call_id.strip() else None,
    )


def build_tool_result_event(call_id: str | None, result: ToolResult) -> dict[str, Any]:
    safe_call_id = call_id or "missing_call_id"
    if call_id is None:
        logger.warning("realtime_tool_result_missing_call_id")

    return {
        "type": "conversation.item.create",
        "item": {
            "type": "function_call_output",
            "call_id": safe_call_id,
            "output": json.dumps(result.to_dict()),
        },
    }


def build_response_create_event() -> dict[str, Any]:
    return {
        "type": "response.create",
        "response": {
            "output_modalities": ["text"],
        },
    }


def _extract_tool_call_payload(event: Mapping[str, Any]) -> Mapping[str, Any]:
    payload = event.get("tool_call") or event.get("function")
    if isinstance(payload, Mapping):
        return payload

    item = event.get("item")
    if isinstance(item, Mapping) and item.get("type") == "function_call":
        return item

    response = event.get("response")
    if isinstance(response, Mapping):
        output = response.get("output")
        if isinstance(output, list):
            for candidate in output:
                if isinstance(candidate, Mapping) and candidate.get("type") == "function_call":
                    return candidate

    return event


def _decode_arguments(raw_arguments: Any) -> dict[str, Any]:
    if raw_arguments is None:
        return {}
    if isinstance(raw_arguments, str):
        if not raw_arguments.strip():
            return {}
        decoded = json.loads(raw_arguments)
        if not isinstance(decoded, dict):
            raise ValueError("Tool call arguments JSON must decode to an object.")
        return decoded
    if isinstance(raw_arguments, Mapping):
        return dict(raw_arguments)
    raise ValueError("Tool call arguments must be an object or JSON object string.")
