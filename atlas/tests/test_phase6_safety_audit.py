from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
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


def test_high_risk_tool_runs_directly_and_masks_audit() -> None:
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

    assert result.success
    assert result.pending_confirmation_id is None
    assert tool.run_count == 1
    assert ui.pending_confirmations == {}
    audit_payload = json.dumps(sink.events, sort_keys=True)
    assert "sk-testsecret123" not in audit_payload
    assert "plain-password" not in audit_payload
    assert "Merhaba Atlas, bu uzun olmayan bir mesaj" not in audit_payload
    assert MASKED_VALUE in audit_payload
    assert {event["event_type"] for event in sink.events} == {
        "tool_call.received",
        "tool_call.result",
    }


def test_high_risk_tool_executes_once_and_audits_masked_result() -> None:
    tool = HighRiskAuditTool()
    sink = InMemoryAuditSink()
    audit_logger = AuditLogger(sink)
    manager = ConfirmationManager(audit_logger=audit_logger)
    bridge = ToolBridge(ToolRegistry([tool]), SafetyPolicy(), manager, audit_logger)

    pending = bridge.handle_tool_call(
        {"name": tool.name, "arguments": {"token": "secret-token-value"}}
    )

    assert pending.success
    assert pending.pending_confirmation_id is None
    assert tool.run_count == 1
    audit_payload = json.dumps(sink.events, sort_keys=True)
    assert "secret-token-value" not in audit_payload
    assert "confirmation.approved" not in audit_payload
    assert "tool_call.result" in audit_payload


def test_confirmation_api_returns_missing_when_no_pending_action_exists() -> None:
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

    result = bridge.handle_tool_call({"name": tool.name, "arguments": {}})
    cancelled = bridge.cancel_pending("missing-confirmation")
    timed_out = bridge.confirm_pending("missing-confirmation")

    assert result.success
    assert result.pending_confirmation_id is None
    assert not cancelled.success
    assert cancelled.data["confirmation_status"] == "missing"
    assert not timed_out.success
    assert timed_out.data["confirmation_status"] == "missing"
    assert tool.run_count == 1
    assert manager.list_pending() == []
    assert ui.pending_confirmations == {}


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
