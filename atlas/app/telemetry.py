from __future__ import annotations

import json
import logging
import math
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from atlas.safety.masking import content_preview, mask_sensitive_data, sanitize_text

logger = logging.getLogger(__name__)

TELEMETRY_SCHEMA_VERSION = "atlas.telemetry.v1"
DEFAULT_TELEMETRY_PATH = "atlas_telemetry.jsonl"

_CONTENT_METRIC_KEYS = {
    "assistant_text",
    "body",
    "command",
    "content",
    "message",
    "prompt",
    "text",
    "transcript",
    "user_text",
}


@dataclass(frozen=True)
class TelemetryEvent:
    event_type: str
    data: dict[str, Any] = field(default_factory=dict)
    created_at_utc: str = ""
    event_id: str = ""
    schema_version: str = TELEMETRY_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TelemetrySummary:
    enabled: bool
    path: str
    event_count: int
    event_type_counts: dict[str, int]
    crash_count: int
    reconnect_count: int
    confirmation_count: int
    latency_p95_ms: dict[str, int]
    last_event_at_utc: str | None = None
    truncated: bool = False
    error: str | None = None
    schema_version: str = TELEMETRY_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LocalTelemetryStore:
    def __init__(
        self,
        path: str | Path,
        *,
        enabled: bool = True,
        max_events: int = 1000,
        max_file_bytes: int = 262144,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self.path = Path(path)
        self.enabled = enabled
        self.max_events = max(1, int(max_events))
        self.max_file_bytes = max(1024, int(max_file_bytes))
        self.clock = clock or (lambda: datetime.now(UTC))
        self.id_factory = id_factory or (lambda: str(uuid4()))

    def record(
        self,
        event_type: str,
        data: Mapping[str, Any] | None = None,
    ) -> TelemetryEvent | None:
        if not self.enabled:
            return None

        event = TelemetryEvent(
            event_type=_normalize_event_type(event_type),
            data=telemetry_payload(data or {}),
            created_at_utc=_format_timestamp(self.clock()),
            event_id=self.id_factory(),
        )
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event.to_dict(), sort_keys=True) + "\n")
            self._enforce_bounds()
        except OSError as exc:
            logger.warning(
                "telemetry_event_write_failed",
                extra={"path": str(self.path), "error": str(exc)},
            )
            return None
        return event

    def read_events(self) -> list[dict[str, Any]]:
        if not self.path.exists() or not self.path.is_file():
            return []

        events: list[dict[str, Any]] = []
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            logger.warning(
                "telemetry_read_failed",
                extra={"path": str(self.path), "error": str(exc)},
            )
            return []

        for line in lines[-self.max_events :]:
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict):
                events.append(event)
        return events

    def summary(self) -> TelemetrySummary:
        if not self.enabled:
            return TelemetrySummary(
                enabled=False,
                path=str(self.path),
                event_count=0,
                event_type_counts={},
                crash_count=0,
                reconnect_count=0,
                confirmation_count=0,
                latency_p95_ms={},
            )

        try:
            events = self.read_events()
        except OSError as exc:
            return TelemetrySummary(
                enabled=True,
                path=str(self.path),
                event_count=0,
                event_type_counts={},
                crash_count=0,
                reconnect_count=0,
                confirmation_count=0,
                latency_p95_ms={},
                error=str(exc),
            )

        type_counts = Counter(_event_type(event) for event in events)
        latency_values = _latency_values(events)
        return TelemetrySummary(
            enabled=True,
            path=str(self.path),
            event_count=len(events),
            event_type_counts=dict(sorted(type_counts.items())),
            crash_count=sum(1 for event in events if _is_crash_event(event)),
            reconnect_count=sum(1 for event in events if _is_reconnect_event(event)),
            confirmation_count=sum(1 for event in events if _is_confirmation_event(event)),
            latency_p95_ms={
                key: _percentile_95(values) for key, values in sorted(latency_values.items())
            },
            last_event_at_utc=_last_event_timestamp(events),
            truncated=_is_file_over_bounds(self.path, self.max_file_bytes),
        )

    def _enforce_bounds(self) -> None:
        if not self.path.exists() or not self.path.is_file():
            return

        lines = self.path.read_text(encoding="utf-8").splitlines()
        bounded = lines[-self.max_events :]
        while bounded and _encoded_size(bounded) > self.max_file_bytes:
            bounded.pop(0)
        self.path.write_text("\n".join(bounded) + ("\n" if bounded else ""), encoding="utf-8")


def build_telemetry_store(
    config: Any,
    *,
    clock: Callable[[], datetime] | None = None,
) -> LocalTelemetryStore:
    return LocalTelemetryStore(
        config.telemetry_path,
        enabled=config.telemetry_enabled,
        max_events=config.telemetry_max_events,
        max_file_bytes=config.telemetry_max_file_bytes,
        clock=clock,
    )


def telemetry_summary_from_config(config: Any) -> dict[str, Any]:
    return build_telemetry_store(config).summary().to_dict()


def telemetry_payload(value: Mapping[str, Any]) -> dict[str, Any]:
    masked = mask_sensitive_data(dict(value))
    safe = _telemetry_safe_value(masked, key=None)
    return safe if isinstance(safe, dict) else {"value": safe}


def _telemetry_safe_value(value: Any, *, key: str | None) -> Any:
    if isinstance(value, Mapping):
        return {
            str(item_key): _telemetry_safe_value(item_value, key=str(item_key))
            for item_key, item_value in value.items()
        }
    if isinstance(value, list | tuple):
        return [_telemetry_safe_value(item, key=None) for item in value]
    if isinstance(value, str):
        normalized_key = _normalize_key(key or "")
        if normalized_key in _CONTENT_METRIC_KEYS:
            return content_preview(value)
        return sanitize_text(value)
    if isinstance(value, int | float | bool) or value is None:
        return value
    return sanitize_text(str(value))


def _latency_values(events: list[dict[str, Any]]) -> dict[str, list[int]]:
    values: dict[str, list[int]] = {}
    for event in events:
        data = event.get("data")
        if isinstance(data, Mapping):
            _collect_latency_values(data, values)
    return values


def _collect_latency_values(value: Mapping[str, Any], output: dict[str, list[int]]) -> None:
    for key, item in value.items():
        normalized_key = _normalize_key(str(key))
        if isinstance(item, Mapping):
            _collect_latency_values(item, output)
            continue
        if isinstance(item, bool) or not isinstance(item, int | float):
            continue
        if normalized_key.endswith("_ms") or normalized_key == "latency_ms":
            output.setdefault(normalized_key, []).append(max(0, int(round(item))))


def _percentile_95(values: list[int]) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return ordered[index]


def _event_type(event: Mapping[str, Any]) -> str:
    event_type = event.get("event_type")
    return str(event_type) if isinstance(event_type, str) and event_type.strip() else "unknown"


def _is_crash_event(event: Mapping[str, Any]) -> bool:
    event_type = _event_type(event)
    data = event.get("data")
    return "crash" in event_type or (isinstance(data, Mapping) and bool(data.get("crash")))


def _is_reconnect_event(event: Mapping[str, Any]) -> bool:
    event_type = _event_type(event)
    return "reconnect" in event_type


def _is_confirmation_event(event: Mapping[str, Any]) -> bool:
    event_type = _event_type(event)
    return event_type.startswith("confirmation.")


def _last_event_timestamp(events: list[dict[str, Any]]) -> str | None:
    for event in reversed(events):
        timestamp = event.get("created_at_utc")
        if isinstance(timestamp, str) and timestamp.strip():
            return timestamp
    return None


def _normalize_event_type(value: str) -> str:
    normalized = value.strip().casefold().replace(" ", "_")
    allowed = set("abcdefghijklmnopqrstuvwxyz0123456789._-")
    cleaned = "".join(character for character in normalized if character in allowed)
    return cleaned[:80] or "event"


def _normalize_key(value: str) -> str:
    return value.strip().casefold().replace("-", "_")


def _format_timestamp(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _encoded_size(lines: list[str]) -> int:
    return len(("\n".join(lines) + ("\n" if lines else "")).encode("utf-8"))


def _is_file_over_bounds(path: Path, max_file_bytes: int) -> bool:
    try:
        return path.exists() and path.stat().st_size > max_file_bytes
    except OSError:
        return False
