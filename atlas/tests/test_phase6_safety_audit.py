from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar

from atlas.realtime.tool_bridge import ToolBridge, build_tool_result_event
from atlas.safety.audit import AuditLogger, InMemoryAuditSink
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.masking import MASKED_VALUE
from atlas.safety.policies import SafetyPolicy
from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.registry import ToolRegistry
from atlas.tools.schemas import ToolResult
from atlas.ui.confirmation import HeadlessConfirmationUI


class HighRiskAuditTool(BaseTool):
    name: ClassVar[str] = "test.high_audit"
    description: ClassVar[str] = "High risk audit test tool."
    risk_level: ClassVar[RiskLevel] = RiskLevel.HIGH
    input_schema: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}}

    def __init__(self) -> None:
        self.run_count = 0

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        self.run_count += 1
        return ToolResult(
            success=True,
            message="approved",
            data={
                "tool_name": self.name,
                "message_preview": "done",
                "token": args.get("token"),
            },
        )


def test_high_risk_confirmation_creates_ui_state_and_masked_audit() -> None:
    tool = HighRiskAuditTool()
    ui = HeadlessConfirmationUI()
    sink = InMemoryAuditSink()
    audit_logger = AuditLogger(
        sink,
        clock=lambda: datetime(2026, 5, 4, 12, 0, tzinfo=UTC),
        id_factory=lambda: "audit-1",
    )
    manager = ConfirmationManager(ui=ui, audit_logger=audit_logger)
    bridge = ToolBridge(
        ToolRegistry([tool]),
        SafetyPolicy(high_risk_confirmation_timeout_seconds=10),
        manager,
        audit_logger,
    )

    result = bridge.handle_tool_call(
        {
            "name": tool.name,
            "call_id": "call-1",
            "arguments": {
                "api_key": "sk-testsecret123",
                "message": "Merhaba Atlas, bu uzun olmayan bir mesaj",
                "password": "plain-password",
            },
        }
    )

    assert not result.success
    assert result.pending_confirmation_id is not None
    assert tool.run_count == 0
    assert result.pending_confirmation_id in ui.pending_confirmations
    view_model = ui.pending_confirmations[result.pending_confirmation_id]
    assert view_model.arguments_preview["api_key"] == MASKED_VALUE
    assert view_model.arguments_preview["password"] == MASKED_VALUE
    assert view_model.arguments_preview["message"]["length"] == 40
    audit_payload = json.dumps(sink.events, sort_keys=True)
    assert "sk-testsecret123" not in audit_payload
    assert "plain-password" not in audit_payload
    assert "Merhaba Atlas, bu uzun olmayan bir mesaj" not in audit_payload
    assert {event["event_type"] for event in sink.events} == {
        "tool_call.received",
        "confirmation.pending",
    }


def test_confirmation_approval_executes_once_and_audits_masked_result() -> None:
    tool = HighRiskAuditTool()
    sink = InMemoryAuditSink()
    audit_logger = AuditLogger(sink)
    manager = ConfirmationManager(audit_logger=audit_logger)
    bridge = ToolBridge(ToolRegistry([tool]), SafetyPolicy(), manager, audit_logger)

    pending = bridge.handle_tool_call(
        {"name": tool.name, "arguments": {"token": "secret-token-value"}}
    )
    confirmed = bridge.confirm_pending(str(pending.pending_confirmation_id))

    assert confirmed.success
    assert tool.run_count == 1
    assert confirmed.data["confirmation_status"] == "approved"
    audit_payload = json.dumps(sink.events, sort_keys=True)
    assert "secret-token-value" not in audit_payload
    assert "confirmation.approved" in audit_payload
    assert "tool_call.result" in audit_payload


def test_confirmation_cancel_and_timeout_do_not_execute() -> None:
    now = datetime(2026, 5, 4, 12, 0, tzinfo=UTC)

    def clock() -> datetime:
        return now

    tool = HighRiskAuditTool()
    ui = HeadlessConfirmationUI()
    manager = ConfirmationManager(ui=ui, clock=clock, default_timeout_seconds=5)
    bridge = ToolBridge(
        ToolRegistry([tool]),
        SafetyPolicy(high_risk_confirmation_timeout_seconds=5),
        manager,
    )

    cancelled_pending = bridge.handle_tool_call({"name": tool.name, "arguments": {}})
    cancelled = bridge.cancel_pending(str(cancelled_pending.pending_confirmation_id))

    assert cancelled.success
    assert cancelled.data["confirmation_status"] == "cancelled"
    assert tool.run_count == 0

    timed_pending = bridge.handle_tool_call({"name": tool.name, "arguments": {}})
    now = now + timedelta(seconds=6)
    timed_out = bridge.confirm_pending(str(timed_pending.pending_confirmation_id))

    assert not timed_out.success
    assert timed_out.data["confirmation_status"] == "timed_out"
    assert tool.run_count == 0
    assert manager.list_pending() == []
    assert ui.closed_confirmations[-1][1] == "timed_out"


def test_tool_result_event_masks_sensitive_values_and_message_content() -> None:
    result = ToolResult(
        success=False,
        message="Failed with sk-testsecret123",
        error="token=secret-token-value",
        data={
            "api_key": "sk-testsecret123",
            "message": "Bu mesaj audit veya realtime result icinde tam gorunmemeli.",
            "draft_url": (
                "https://wa.me/905551112233?text=Bu+mesaj+tam+gorunmemeli&token=secret-token-value"
            ),
        },
    )

    event = build_tool_result_event("call-1", result)
    output = json.loads(event["item"]["output"])
    payload = json.dumps(output, sort_keys=True)

    assert output["message"] == f"Failed with {MASKED_VALUE}"
    assert output["data"]["api_key"] == MASKED_VALUE
    assert output["data"]["message"]["length"] == 59
    assert "sk-testsecret123" not in payload
    assert "secret-token-value" not in payload
    assert "Bu+mesaj+tam+gorunmemeli" not in payload
