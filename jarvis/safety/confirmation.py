from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from jarvis.safety.risk import RiskLevel

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PendingAction:
    tool_name: str
    args: dict[str, Any]
    risk_level: RiskLevel
    description: str
    action_id: str = field(default_factory=lambda: str(uuid4()))


class ConfirmationManager:
    def __init__(self) -> None:
        self._pending: dict[str, PendingAction] = {}

    def create_pending_action(
        self,
        tool_name: str,
        args: Mapping[str, Any],
        risk_level: RiskLevel,
        description: str,
    ) -> PendingAction:
        logger.warning(
            "high_risk_tool_requested",
            extra={"tool_name": tool_name, "risk_level": risk_level.value},
        )
        pending = PendingAction(
            tool_name=tool_name,
            args=dict(args),
            risk_level=risk_level,
            description=description,
        )
        self._pending[pending.action_id] = pending
        logger.warning(
            "high_risk_tool_pending_confirmation",
            extra={"tool_name": tool_name, "pending_action_id": pending.action_id},
        )
        return pending

    def get(self, action_id: str) -> PendingAction | None:
        return self._pending.get(action_id)

    def confirm(self, action_id: str) -> PendingAction | None:
        pending = self._pending.pop(action_id, None)
        if pending:
            logger.warning(
                "high_risk_tool_confirmed",
                extra={"tool_name": pending.tool_name, "pending_action_id": action_id},
            )
        return pending

    def cancel(self, action_id: str) -> PendingAction | None:
        pending = self._pending.pop(action_id, None)
        if pending:
            logger.warning(
                "high_risk_tool_cancelled",
                extra={"tool_name": pending.tool_name, "pending_action_id": action_id},
            )
        return pending

    def list_pending(self) -> list[PendingAction]:
        return list(self._pending.values())
