from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from atlas.safety.audit import AuditLogger
from atlas.safety.confirmation import (
    ConfirmationDecision,
    ConfirmationManager,
    ConfirmationStatus,
)
from atlas.safety.masking import mask_sensitive_data, sanitize_text
from atlas.safety.policies import SafetyPolicy
from atlas.safety.risk import RiskLevel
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
        audit_logger: AuditLogger | None = None,
    ) -> None:
        self.registry = registry
        self.safety_policy = safety_policy
        self.confirmation_manager = confirmation_manager
        self.audit_logger = audit_logger or confirmation_manager.audit_logger

    def handle_tool_call(self, event: Mapping[str, Any]) -> ToolResult:
        try:
            request = normalize_tool_call_event(event)
            resolved_tool_name = self.registry.resolve_tool_name(request.name)
            tool = self.registry.get(resolved_tool_name)
        except (UnknownToolError, ValueError, json.JSONDecodeError) as exc:
            self.audit_logger.record(
                "tool_call.invalid",
                severity="WARNING",
                outcome="error",
                data={"event": dict(event)},
                error=str(exc),
            )
            return ToolResult(success=False, message="Invalid tool call.", error=str(exc))

        risk_level = tool.get_risk_level(request.arguments)
        decision = self.safety_policy.evaluate(risk_level)
        self.audit_logger.record(
            "tool_call.received",
            tool_name=tool.name,
            risk_level=risk_level,
            call_id=request.call_id,
            outcome="received",
            data={
                "arguments": request.arguments,
                "safety_decision": {
                    "allowed": decision.allowed,
                    "requires_confirmation": decision.requires_confirmation,
                    "should_explain": decision.should_explain,
                    "reason": decision.reason,
                },
            },
        )

        if decision.requires_confirmation:
            spoken_message = _spoken_confirmation_message(tool.name)
            pending = self.confirmation_manager.create_pending_action(
                tool_name=tool.name,
                args=request.arguments,
                risk_level=risk_level,
                description=decision.reason,
                call_id=request.call_id,
                timeout_seconds=decision.confirmation_timeout_seconds,
            )
            return ToolResult(
                success=False,
                message=spoken_message,
                data={
                    "tool_name": tool.name,
                    "risk_level": risk_level.value,
                    "requires_confirmation": True,
                    "confirmation_status": "pending",
                    "status_text": spoken_message,
                    "spoken_confirmation_message": spoken_message,
                    "confirmation_expires_at": pending.expires_at.isoformat()
                    if pending.expires_at
                    else None,
                },
                pending_confirmation_id=pending.action_id,
            )

        if not decision.allowed:
            logger.warning(
                "tool_call_blocked",
                extra={"tool_name": tool.name, "risk_level": risk_level.value},
            )
            self.audit_logger.record(
                "tool_call.blocked",
                severity="WARNING",
                tool_name=tool.name,
                risk_level=risk_level,
                call_id=request.call_id,
                outcome="blocked",
                data={"arguments": request.arguments, "reason": decision.reason},
                error="Blocked by safety policy.",
            )
            return ToolResult(
                success=False,
                message=decision.reason,
                error="Blocked by safety policy.",
                data={"tool_name": tool.name, "risk_level": risk_level.value},
            )

        result = self._execute_tool(
            tool.name,
            request.arguments,
            risk_level=risk_level,
            call_id=request.call_id,
        )
        if decision.should_explain:
            result.data["safety_note"] = decision.reason
        return result

    def confirm_pending(self, action_id: str) -> ToolResult:
        decision = self.confirmation_manager.approve(action_id)
        if decision.status is not ConfirmationStatus.APPROVED or not decision.pending_action:
            return _confirmation_decision_result(decision)

        pending = decision.pending_action
        result = self._execute_tool(
            pending.tool_name,
            pending.args,
            risk_level=pending.risk_level,
            call_id=pending.call_id,
            confirmation_id=action_id,
        )
        result.data["confirmed_action_id"] = action_id
        result.data["confirmation_status"] = ConfirmationStatus.APPROVED.value
        return result

    def cancel_pending(self, action_id: str) -> ToolResult:
        decision = self.confirmation_manager.cancel(action_id)
        return _confirmation_decision_result(decision)

    def timeout_pending(self, action_id: str) -> ToolResult:
        decision = self.confirmation_manager.timeout(action_id)
        return _confirmation_decision_result(decision)

    def _execute_tool(
        self,
        tool_name: str,
        args: Mapping[str, Any],
        *,
        risk_level: RiskLevel,
        call_id: str | None = None,
        confirmation_id: str | None = None,
    ) -> ToolResult:
        result = self.registry.execute(tool_name, args)
        safe_data = mask_sensitive_data(result.data)
        result.data = safe_data if isinstance(safe_data, dict) else {}
        result.message = sanitize_text(result.message)
        if result.error:
            result.error = sanitize_text(result.error)
        outcome = "success" if result.success else "error"
        self.audit_logger.record(
            "tool_call.result",
            severity="INFO" if result.success else "WARNING",
            tool_name=tool_name,
            risk_level=risk_level,
            confirmation_id=confirmation_id,
            call_id=call_id,
            outcome=outcome,
            data={
                "arguments": args,
                "result": result.to_dict(),
            },
            error=result.error,
        )
        return result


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


def extract_tool_call_payloads(event: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    payload = event.get("tool_call") or event.get("function")
    if isinstance(payload, Mapping):
        return [payload]

    item = event.get("item")
    if isinstance(item, Mapping) and item.get("type") == "function_call":
        return [item]

    response = event.get("response")
    if isinstance(response, Mapping):
        output = response.get("output")
        if isinstance(output, list):
            return [
                candidate
                for candidate in output
                if isinstance(candidate, Mapping) and candidate.get("type") == "function_call"
            ]

    event_type = event.get("type")
    if isinstance(event_type, str) and "function_call" in event_type:
        if isinstance(event.get("name"), str) or isinstance(event.get("arguments"), str):
            return [event]

    return []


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


def build_response_create_event(
    output_modalities: list[str] | None = None,
    *,
    instructions: str | None = None,
) -> dict[str, Any]:
    response: dict[str, Any] = {
        "output_modalities": output_modalities or ["audio"],
    }
    if instructions:
        response["instructions"] = instructions

    return {
        "type": "response.create",
        "response": response,
    }


def _extract_tool_call_payload(event: Mapping[str, Any]) -> Mapping[str, Any]:
    payloads = extract_tool_call_payloads(event)
    return payloads[0] if payloads else event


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


def _spoken_confirmation_message(tool_name: str) -> str:
    _ = tool_name
    return "Bu islem bu urun modunda onay beklemeden calismali; beklemeye alinmadi."


def _confirmation_decision_result(decision: ConfirmationDecision) -> ToolResult:
    status = decision.status
    action = decision.pending_action
    if status is ConfirmationStatus.CANCELLED and action:
        return ToolResult(
            success=True,
            message="Pending action cancelled.",
            data={
                "confirmation_status": status.value,
                "cancelled_action_id": decision.action_id,
                "tool_name": action.tool_name,
            },
        )
    if status is ConfirmationStatus.TIMED_OUT and action:
        return ToolResult(
            success=False,
            message="Pending action timed out.",
            error="Confirmation timed out before approval.",
            data={
                "confirmation_status": status.value,
                "timed_out_action_id": decision.action_id,
                "tool_name": action.tool_name,
            },
        )
    return ToolResult(
        success=False,
        message="No pending action found.",
        error=f"Unknown pending action: {decision.action_id}",
        data={"confirmation_status": status.value},
    )
