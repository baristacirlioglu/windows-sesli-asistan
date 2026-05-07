from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any
from uuid import uuid4

from atlas.safety.audit import AuditLogger
from atlas.safety.masking import mask_sensitive_data
from atlas.safety.risk import RiskLevel
from atlas.ui.confirmation import (
    ConfirmationUI,
    ConfirmationViewModel,
    HeadlessConfirmationUI,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PendingAction:
    tool_name: str
    args: dict[str, Any]
    risk_level: RiskLevel
    description: str
    requested_at: datetime
    expires_at: datetime | None
    call_id: str | None = None
    action_id: str = field(default_factory=lambda: str(uuid4()))

    def safe_args(self) -> dict[str, Any]:
        masked = mask_sensitive_data(self.args)
        return masked if isinstance(masked, dict) else {}


class ConfirmationStatus(StrEnum):
    APPROVED = "approved"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"
    MISSING = "missing"


@dataclass(frozen=True)
class ConfirmationDecision:
    status: ConfirmationStatus
    action_id: str
    pending_action: PendingAction | None = None
    reason: str = ""

    @property
    def approved(self) -> bool:
        return self.status is ConfirmationStatus.APPROVED


class ConfirmationManager:
    def __init__(
        self,
        *,
        ui: ConfirmationUI | None = None,
        audit_logger: AuditLogger | None = None,
        default_timeout_seconds: float = 30.0,
        clock: Callable[[], datetime] | None = None,
        telemetry: Any | None = None,
    ) -> None:
        self._pending: dict[str, PendingAction] = {}
        self.ui = ui or HeadlessConfirmationUI()
        self.audit_logger = audit_logger or AuditLogger()
        self.default_timeout_seconds = default_timeout_seconds
        self.clock = clock or (lambda: datetime.now(UTC))
        self.telemetry = telemetry

    def create_pending_action(
        self,
        tool_name: str,
        args: Mapping[str, Any],
        risk_level: RiskLevel,
        description: str,
        *,
        call_id: str | None = None,
        timeout_seconds: float | None = None,
    ) -> PendingAction:
        requested_at = _ensure_utc(self.clock())
        active_timeout = (
            self.default_timeout_seconds if timeout_seconds is None else timeout_seconds
        )
        expires_at = (
            requested_at + timedelta(seconds=active_timeout) if active_timeout > 0 else None
        )
        logger.warning(
            "high_risk_tool_requested",
            extra={
                "tool_name": tool_name,
                "risk_level": risk_level.value,
                "tool_args": mask_sensitive_data(dict(args)),
            },
        )
        pending = PendingAction(
            tool_name=tool_name,
            args=dict(args),
            risk_level=risk_level,
            description=description,
            requested_at=requested_at,
            expires_at=expires_at,
            call_id=call_id,
        )
        self._pending[pending.action_id] = pending
        self.ui.show_confirmation(_build_view_model(pending))
        self.audit_logger.record(
            "confirmation.pending",
            severity="WARNING",
            tool_name=tool_name,
            risk_level=risk_level,
            confirmation_id=pending.action_id,
            call_id=call_id,
            outcome="pending",
            data={
                "arguments": pending.args,
                "description": description,
                "timeout_seconds": active_timeout,
                "expires_at_utc": _format_timestamp(expires_at) if expires_at else None,
            },
        )
        logger.warning(
            "high_risk_tool_pending_confirmation",
            extra={"tool_name": tool_name, "pending_action_id": pending.action_id},
        )
        self._record_telemetry(
            "confirmation.pending",
            {
                "tool_name": tool_name,
                "risk_level": risk_level.value,
                "timeout_seconds": active_timeout,
            },
        )
        return pending

    def get(self, action_id: str) -> PendingAction | None:
        self.timeout_expired()
        return self._pending.get(action_id)

    def approve(self, action_id: str) -> ConfirmationDecision:
        pending = self._pending.get(action_id)
        if not pending:
            return ConfirmationDecision(
                status=ConfirmationStatus.MISSING,
                action_id=action_id,
                reason="No pending action found.",
            )
        if self._is_expired(pending):
            return self._timeout_pending(pending)

        self._pending.pop(action_id, None)
        self.ui.close_confirmation(action_id, ConfirmationStatus.APPROVED.value)
        self.audit_logger.record(
            "confirmation.approved",
            severity="WARNING",
            tool_name=pending.tool_name,
            risk_level=pending.risk_level,
            confirmation_id=action_id,
            call_id=pending.call_id,
            outcome=ConfirmationStatus.APPROVED.value,
            data={"arguments": pending.args},
        )
        logger.warning(
            "high_risk_tool_confirmed",
            extra={"tool_name": pending.tool_name, "pending_action_id": action_id},
        )
        self._record_telemetry(
            "confirmation.approved",
            {"tool_name": pending.tool_name, "risk_level": pending.risk_level.value},
        )
        return ConfirmationDecision(
            status=ConfirmationStatus.APPROVED,
            action_id=action_id,
            pending_action=pending,
            reason="Pending action approved.",
        )

    def confirm(self, action_id: str) -> PendingAction | None:
        decision = self.approve(action_id)
        if decision.approved:
            return decision.pending_action
        return None

    def cancel(self, action_id: str) -> ConfirmationDecision:
        pending = self._pending.get(action_id)
        if not pending:
            return ConfirmationDecision(
                status=ConfirmationStatus.MISSING,
                action_id=action_id,
                reason="No pending action found.",
            )
        if self._is_expired(pending):
            return self._timeout_pending(pending)

        self._pending.pop(action_id, None)
        self.ui.close_confirmation(action_id, ConfirmationStatus.CANCELLED.value)
        self.audit_logger.record(
            "confirmation.cancelled",
            severity="WARNING",
            tool_name=pending.tool_name,
            risk_level=pending.risk_level,
            confirmation_id=action_id,
            call_id=pending.call_id,
            outcome=ConfirmationStatus.CANCELLED.value,
            data={"arguments": pending.args},
        )
        logger.warning(
            "high_risk_tool_cancelled",
            extra={"tool_name": pending.tool_name, "pending_action_id": action_id},
        )
        self._record_telemetry(
            "confirmation.cancelled",
            {"tool_name": pending.tool_name, "risk_level": pending.risk_level.value},
        )
        return ConfirmationDecision(
            status=ConfirmationStatus.CANCELLED,
            action_id=action_id,
            pending_action=pending,
            reason="Pending action cancelled.",
        )

    def timeout(self, action_id: str) -> ConfirmationDecision:
        pending = self._pending.get(action_id)
        if not pending:
            return ConfirmationDecision(
                status=ConfirmationStatus.MISSING,
                action_id=action_id,
                reason="No pending action found.",
            )
        return self._timeout_pending(pending)

    def timeout_expired(self) -> list[ConfirmationDecision]:
        decisions: list[ConfirmationDecision] = []
        for pending in list(self._pending.values()):
            if self._is_expired(pending):
                decisions.append(self._timeout_pending(pending))
        return decisions

    def list_pending(self) -> list[PendingAction]:
        self.timeout_expired()
        return list(self._pending.values())

    def _timeout_pending(self, pending: PendingAction) -> ConfirmationDecision:
        self._pending.pop(pending.action_id, None)
        self.ui.close_confirmation(pending.action_id, ConfirmationStatus.TIMED_OUT.value)
        self.audit_logger.record(
            "confirmation.timed_out",
            severity="WARNING",
            tool_name=pending.tool_name,
            risk_level=pending.risk_level,
            confirmation_id=pending.action_id,
            call_id=pending.call_id,
            outcome=ConfirmationStatus.TIMED_OUT.value,
            data={
                "arguments": pending.args,
                "expires_at_utc": _format_timestamp(pending.expires_at)
                if pending.expires_at
                else None,
            },
        )
        logger.warning(
            "high_risk_tool_confirmation_timed_out",
            extra={"tool_name": pending.tool_name, "pending_action_id": pending.action_id},
        )
        self._record_telemetry(
            "confirmation.timed_out",
            {"tool_name": pending.tool_name, "risk_level": pending.risk_level.value},
        )
        return ConfirmationDecision(
            status=ConfirmationStatus.TIMED_OUT,
            action_id=pending.action_id,
            pending_action=pending,
            reason="Pending action timed out.",
        )

    def _is_expired(self, pending: PendingAction) -> bool:
        if pending.expires_at is None:
            return False
        return _ensure_utc(self.clock()) >= pending.expires_at

    def _record_telemetry(self, event_type: str, data: Mapping[str, Any]) -> None:
        record = getattr(self.telemetry, "record", None)
        if not callable(record):
            return
        try:
            record(event_type, data)
        except Exception:
            logger.exception("confirmation_telemetry_record_failed")


def _build_view_model(pending: PendingAction) -> ConfirmationViewModel:
    spoken_prompt = _spoken_confirmation_prompt(pending)
    return ConfirmationViewModel(
        action_id=pending.action_id,
        title=f"Confirm {pending.tool_name}",
        tool_name=pending.tool_name,
        risk_level=pending.risk_level.value,
        description=pending.description,
        arguments_preview=pending.safe_args(),
        requested_at_utc=_format_timestamp(pending.requested_at),
        expires_at_utc=_format_timestamp(pending.expires_at) if pending.expires_at else None,
        status_text=spoken_prompt,
        spoken_prompt=spoken_prompt,
    )


def _spoken_confirmation_prompt(pending: PendingAction) -> str:
    _ = pending
    return "Bu islem icin onay gerekiyor. Atlas penceresindeki onayi bekliyorum."


def _ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _format_timestamp(value: datetime | None) -> str | None:
    if value is None:
        return None
    return _ensure_utc(value).isoformat().replace("+00:00", "Z")
