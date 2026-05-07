from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, is_dataclass
from datetime import UTC, datetime
from enum import Enum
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
    source_id: str
    path: str
    included_bytes: int
    original_bytes: int
    truncated: bool
    content: str


@dataclass(frozen=True)
class DiagnosticLogSource:
    source_id: str
    label: str
    path: str
    enabled: bool = True
    exists: bool = False
    size_bytes: int = 0


@dataclass(frozen=True)
class DiagnosticSourceResult:
    source_id: str
    label: str
    path: str
    enabled: bool
    exists: bool
    included: bool
    missing: bool
    truncated: bool
    included_bytes: int = 0
    original_bytes: int = 0


@dataclass(frozen=True)
class DiagnosticExportPlan:
    export_path: str
    package_location: str
    log_sources: tuple[DiagnosticLogSource, ...]
    limits: DiagnosticExportLimits
    include_status: bool = True
    include_settings: bool = True
    include_telemetry: bool = True


@dataclass(frozen=True)
class DiagnosticExportResult:
    success: bool
    export_path: str
    package_location: str
    log_count: int
    included_bytes: int
    truncated: bool
    error: str | None = None
    source_count: int = 0
    included_source_ids: tuple[str, ...] = ()
    missing_source_ids: tuple[str, ...] = ()
    truncated_source_ids: tuple[str, ...] = ()
    source_results: tuple[DiagnosticSourceResult, ...] = ()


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
        log_sources: list[DiagnosticLogSource] | tuple[DiagnosticLogSource, ...] | None = None,
        status: Any | None = None,
        settings: Any | None = None,
        telemetry: Any | None = None,
    ) -> DiagnosticExportResult:
        destination = Path(output_path)
        sources = (
            tuple(log_sources)
            if log_sources is not None
            else _sources_from_paths(tuple(log_paths or []))
        )
        logs, included_bytes, truncated = self._read_bounded_logs(sources)
        source_results = _source_results(
            sources,
            logs,
            limits=self.limits,
            truncated_any=truncated,
        )
        bundle = {
            "schema_version": DIAGNOSTIC_SCHEMA_VERSION,
            "created_at_utc": _format_timestamp(self.clock()),
            "limits": asdict(self.limits),
            "status": mask_sensitive_data(diagnostic_payload(status)),
            "settings": mask_sensitive_data(diagnostic_payload(settings)),
            "telemetry": mask_sensitive_data(diagnostic_payload(telemetry)),
            "log_sources": [asdict(source) for source in sources],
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
                package_location=str(destination.parent),
                log_count=len(logs),
                included_bytes=included_bytes,
                truncated=truncated,
                error=str(exc),
                source_count=len(sources),
                included_source_ids=tuple(log.source_id for log in logs),
                missing_source_ids=_missing_source_ids(sources),
                truncated_source_ids=_truncated_source_ids(source_results),
                source_results=source_results,
            )

        return DiagnosticExportResult(
            success=True,
            export_path=str(destination),
            package_location=str(destination.parent),
            log_count=len(logs),
            included_bytes=included_bytes,
            truncated=truncated,
            source_count=len(sources),
            included_source_ids=tuple(log.source_id for log in logs),
            missing_source_ids=_missing_source_ids(sources),
            truncated_source_ids=_truncated_source_ids(source_results),
            source_results=source_results,
        )

    def _read_bounded_logs(
        self,
        log_sources: tuple[DiagnosticLogSource, ...],
    ) -> tuple[list[DiagnosticLogExport], int, bool]:
        exports: list[DiagnosticLogExport] = []
        total_bytes = 0
        truncated_any = False
        enabled_sources = tuple(source for source in log_sources if source.enabled)
        for source in enabled_sources[: self.limits.max_files]:
            path = Path(source.path)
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
                    source=source.label,
                    source_id=source.source_id,
                    path=str(path),
                    included_bytes=included_bytes,
                    original_bytes=original_bytes,
                    truncated=file_truncated,
                    content=safe_content,
                )
            )

        if len(enabled_sources) > self.limits.max_files:
            truncated_any = True
        return exports, total_bytes, truncated_any


def export_runtime_diagnostics(
    config: AtlasConfig,
    *,
    status: Any | None = None,
    settings: Any | None = None,
    telemetry: Any | None = None,
    extra_log_paths: list[str | Path] | tuple[str | Path, ...] = (),
    clock: Callable[[], datetime] | None = None,
    exporter: DiagnosticExporter | None = None,
) -> tuple[DiagnosticExportPlan, DiagnosticExportResult]:
    plan = build_diagnostic_export_plan(
        config,
        clock=clock,
        extra_log_paths=extra_log_paths,
    )
    active_exporter = exporter or DiagnosticExporter(limits=plan.limits, clock=clock)
    result = active_exporter.export(
        output_path=plan.export_path,
        log_sources=plan.log_sources,
        status=diagnostic_payload(status),
        settings=diagnostic_payload(settings),
        telemetry=telemetry if telemetry is not None else _telemetry_summary_from_config(config),
    )
    return plan, result


def diagnostic_payload(value: Any | None) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        raw_payload = value
    elif is_dataclass(value) and not isinstance(value, type):
        raw_payload = asdict(value)
    else:
        try:
            raw_payload = {
                key: item for key, item in vars(value).items() if not key.startswith("_")
            }
        except TypeError:
            raw_payload = {"value": value}
    safe_payload = _json_safe(raw_payload)
    return safe_payload if isinstance(safe_payload, dict) else {"value": safe_payload}


def build_diagnostic_export_plan(
    config: AtlasConfig,
    *,
    clock: Callable[[], datetime] | None = None,
    extra_log_paths: list[str | Path] | tuple[str | Path, ...] = (),
) -> DiagnosticExportPlan:
    now = clock() if clock else datetime.now(UTC)
    export_directory = Path(config.diagnostic_export_path)
    export_path = export_directory / f"atlas-diagnostics-{_filename_timestamp(now)}.json"
    return DiagnosticExportPlan(
        export_path=str(export_path),
        package_location=str(export_directory),
        log_sources=discover_diagnostic_log_sources(config, extra_log_paths=extra_log_paths),
        limits=DiagnosticExportLimits.from_config(config),
    )


def _telemetry_summary_from_config(config: AtlasConfig) -> dict[str, Any]:
    try:
        from atlas.app.telemetry import telemetry_summary_from_config

        return telemetry_summary_from_config(config)
    except Exception as exc:
        return {"enabled": getattr(config, "telemetry_enabled", False), "error": str(exc)}


def discover_diagnostic_log_sources(
    config: AtlasConfig,
    *,
    extra_log_paths: list[str | Path] | tuple[str | Path, ...] = (),
) -> tuple[DiagnosticLogSource, ...]:
    sources: list[tuple[str, str, str | Path]] = []
    if config.log_path:
        sources.append(("app_log", "Application log", config.log_path))
    if config.audit_log_path:
        sources.append(("audit_log", "Audit log", config.audit_log_path))
    for index, path in enumerate(extra_log_paths, start=1):
        sources.append((f"extra_log_{index}", Path(path).name, path))

    seen: set[str] = set()
    discovered: list[DiagnosticLogSource] = []
    for source_id, label, raw_path in sources:
        path = Path(raw_path)
        normalized = str(path)
        if normalized in seen:
            continue
        seen.add(normalized)
        exists = path.exists() and path.is_file()
        discovered.append(
            DiagnosticLogSource(
                source_id=source_id,
                label=label,
                path=normalized,
                enabled=True,
                exists=exists,
                size_bytes=path.stat().st_size if exists else 0,
            )
        )
    return tuple(discovered)


def _sources_from_paths(paths: tuple[str | Path, ...]) -> tuple[DiagnosticLogSource, ...]:
    sources: list[DiagnosticLogSource] = []
    for index, raw_path in enumerate(paths, start=1):
        path = Path(raw_path)
        exists = path.exists() and path.is_file()
        sources.append(
            DiagnosticLogSource(
                source_id=f"log_{index}",
                label=path.name,
                path=str(path),
                exists=exists,
                size_bytes=path.stat().st_size if exists else 0,
            )
        )
    return tuple(sources)


def _missing_source_ids(sources: tuple[DiagnosticLogSource, ...]) -> tuple[str, ...]:
    missing: list[str] = []
    for source in sources:
        if not source.enabled:
            continue
        path = Path(source.path)
        if not path.exists() or not path.is_file():
            missing.append(source.source_id)
    return tuple(missing)


def _source_results(
    sources: tuple[DiagnosticLogSource, ...],
    logs: list[DiagnosticLogExport],
    *,
    limits: DiagnosticExportLimits,
    truncated_any: bool,
) -> tuple[DiagnosticSourceResult, ...]:
    logs_by_id = {log.source_id: log for log in logs}
    enabled_index = 0
    results: list[DiagnosticSourceResult] = []
    for source in sources:
        log = logs_by_id.get(source.source_id)
        path = Path(source.path)
        exists = path.exists() and path.is_file()
        over_file_limit = source.enabled and enabled_index >= limits.max_files
        if source.enabled:
            enabled_index += 1
        missing = source.enabled and not exists
        skipped_by_limit = source.enabled and exists and log is None and truncated_any
        results.append(
            DiagnosticSourceResult(
                source_id=source.source_id,
                label=source.label,
                path=source.path,
                enabled=source.enabled,
                exists=exists,
                included=log is not None,
                missing=missing,
                truncated=bool(log.truncated) if log else over_file_limit or skipped_by_limit,
                included_bytes=log.included_bytes if log else 0,
                original_bytes=log.original_bytes
                if log
                else (path.stat().st_size if exists else 0),
            )
        )
    return tuple(results)


def _truncated_source_ids(
    source_results: tuple[DiagnosticSourceResult, ...],
) -> tuple[str, ...]:
    return tuple(source.source_id for source in source_results if source.truncated)


def _format_timestamp(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _filename_timestamp(value: datetime) -> str:
    return _format_timestamp(value).replace("-", "").replace(":", "").replace("+", "")


def _json_safe(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return _json_safe(asdict(value))
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_json_safe(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, str | int | float | bool) or value is None:
        return value
    return str(value)
