from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from atlas.app.config import AtlasConfig
from atlas.safety.masking import mask_sensitive_data, sanitize_text

DIAGNOSTIC_SCHEMA_VERSION = "atlas.diagnostics.v1"


@dataclass(frozen=True)
class DiagnosticExportLimits:
    max_files: int = 20
    max_file_bytes: int = 65536
    max_total_bytes: int = 262144

    @classmethod
    def from_config(cls, config: AtlasConfig) -> DiagnosticExportLimits:
        return cls(
            max_files=max(1, config.diagnostic_max_files),
            max_file_bytes=max(1024, config.diagnostic_max_file_bytes),
            max_total_bytes=max(1024, config.diagnostic_max_total_bytes),
        )


@dataclass(frozen=True)
class DiagnosticLogExport:
    source: str
    included_bytes: int
    original_bytes: int
    truncated: bool
    content: str


@dataclass(frozen=True)
class DiagnosticExportResult:
    success: bool
    export_path: str
    log_count: int
    included_bytes: int
    truncated: bool
    error: str | None = None


class DiagnosticExporter:
    def __init__(
        self,
        *,
        limits: DiagnosticExportLimits | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.limits = limits or DiagnosticExportLimits()
        self.clock = clock or (lambda: datetime.now(UTC))

    def export(
        self,
        *,
        output_path: str | Path,
        log_paths: list[str | Path] | None = None,
        status: dict[str, Any] | None = None,
        settings: dict[str, Any] | None = None,
    ) -> DiagnosticExportResult:
        destination = Path(output_path)
        logs, included_bytes, truncated = self._read_bounded_logs(log_paths or [])
        bundle = {
            "schema_version": DIAGNOSTIC_SCHEMA_VERSION,
            "created_at_utc": _format_timestamp(self.clock()),
            "limits": asdict(self.limits),
            "status": mask_sensitive_data(status or {}),
            "settings": mask_sensitive_data(settings or {}),
            "logs": [asdict(log) for log in logs],
        }

        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(
                json.dumps(bundle, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            return DiagnosticExportResult(
                success=False,
                export_path=str(destination),
                log_count=len(logs),
                included_bytes=included_bytes,
                truncated=truncated,
                error=str(exc),
            )

        return DiagnosticExportResult(
            success=True,
            export_path=str(destination),
            log_count=len(logs),
            included_bytes=included_bytes,
            truncated=truncated,
        )

    def _read_bounded_logs(
        self,
        log_paths: list[str | Path],
    ) -> tuple[list[DiagnosticLogExport], int, bool]:
        exports: list[DiagnosticLogExport] = []
        total_bytes = 0
        truncated_any = False
        for raw_path in log_paths[: self.limits.max_files]:
            path = Path(raw_path)
            if not path.exists() or not path.is_file():
                continue

            original = path.read_bytes()
            original_bytes = len(original)
            file_bytes = original[: self.limits.max_file_bytes]
            file_truncated = original_bytes > len(file_bytes)
            remaining = self.limits.max_total_bytes - total_bytes
            if remaining <= 0:
                truncated_any = True
                break
            if len(file_bytes) > remaining:
                file_bytes = file_bytes[:remaining]
                file_truncated = True

            safe_content = sanitize_text(file_bytes.decode("utf-8", errors="replace"))
            safe_bytes = safe_content.encode("utf-8")
            if len(safe_bytes) > remaining:
                safe_content = safe_bytes[:remaining].decode("utf-8", errors="ignore")
                file_truncated = True
            included_bytes = len(safe_content.encode("utf-8"))
            total_bytes += included_bytes
            truncated_any = truncated_any or file_truncated
            exports.append(
                DiagnosticLogExport(
                    source=path.name,
                    included_bytes=included_bytes,
                    original_bytes=original_bytes,
                    truncated=file_truncated,
                    content=safe_content,
                )
            )

        if len(log_paths) > self.limits.max_files:
            truncated_any = True
        return exports, total_bytes, truncated_any


def _format_timestamp(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
