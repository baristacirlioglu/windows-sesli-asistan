from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

from atlas.safety.masking import mask_sensitive_data, sanitize_text
from atlas.safety.risk import RiskLevel

logger = logging.getLogger(__name__)

AUDIT_SCHEMA_VERSION = "atlas.audit.v1"


class AuditSink(Protocol):
    def write(self, event: dict[str, Any]) -> None:
        raise NotImplementedError


@dataclass(frozen=True)
class AuditEvent:
    event_type: str
    severity: str
    event_id: str
    timestamp_utc: str
    tool_name: str | None = None
    risk_level: str | None = None
    confirmation_id: str | None = None
    call_id: str | None = None
    outcome: str | None = None
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    schema_version: str = AUDIT_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "event_id": self.event_id,
            "timestamp_utc": self.timestamp_utc,
            "event_type": self.event_type,
            "severity": self.severity,
            "tool_name": self.tool_name,
            "risk_level": self.risk_level,
            "confirmation_id": self.confirmation_id,
            "call_id": self.call_id,
            "outcome": self.outcome,
            "data": self.data,
            "error": self.error,
        }


class LoggingAuditSink:
    def write(self, event: dict[str, Any]) -> None:
        logger.info("atlas_audit_event %s", json.dumps(event, sort_keys=True))


class InMemoryAuditSink:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def write(self, event: dict[str, Any]) -> None:
        self.events.append(event)


class JsonlAuditSink:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def write(self, event: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, sort_keys=True))
            handle.write("\n")


class AuditLogger:
    def __init__(
        self,
        sink: AuditSink | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self.sink = sink or LoggingAuditSink()
        self.clock = clock or (lambda: datetime.now(UTC))
        self.id_factory = id_factory or (lambda: str(uuid4()))

    def record(
        self,
        event_type: str,
        *,
        severity: str = "INFO",
        tool_name: str | None = None,
        risk_level: RiskLevel | str | None = None,
        confirmation_id: str | None = None,
        call_id: str | None = None,
        outcome: str | None = None,
        data: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            event_type=event_type,
            severity=severity.upper(),
            event_id=self.id_factory(),
            timestamp_utc=_format_timestamp(self.clock()),
            tool_name=tool_name,
            risk_level=_risk_value(risk_level),
            confirmation_id=confirmation_id,
            call_id=call_id,
            outcome=outcome,
            data=mask_sensitive_data(data or {}),
            error=sanitize_text(error) if error else None,
        )
        self.sink.write(event.to_dict())
        return event


def _risk_value(risk_level: RiskLevel | str | None) -> str | None:
    if isinstance(risk_level, RiskLevel):
        return risk_level.value
    return risk_level


def _format_timestamp(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
