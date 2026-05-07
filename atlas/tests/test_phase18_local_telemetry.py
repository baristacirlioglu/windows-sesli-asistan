from __future__ import annotations

import json
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from atlas.app.config import load_config, resolve_user_data_config_paths
from atlas.app.logging_config import setup_logging
from atlas.app.telemetry import LocalTelemetryStore, build_telemetry_store
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.risk import RiskLevel
from atlas.ui.diagnostics import export_runtime_diagnostics


class IncrementingClock:
    def __init__(self) -> None:
        self.current = datetime(2026, 5, 7, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        value = self.current
        self.current = self.current + timedelta(seconds=1)
        return value


def test_local_telemetry_writes_bounded_masked_summary(tmp_path: Path) -> None:
    store = LocalTelemetryStore(
        tmp_path / "atlas_telemetry.jsonl",
        max_events=3,
        max_file_bytes=4096,
        clock=IncrementingClock(),
        id_factory=lambda: "event-id",
    )

    secret = "sk-" + ("x" * 16)
    store.record("Realtime Latency", {"latency_ms": 10, "text": "hello " * 20})
    store.record("realtime.latency", {"latency_ms": 20, "api_key": secret})
    store.record("realtime.reconnect_attempt", {"reconnect_ms": 30, "success": True})
    store.record("crash.unhandled_exception", {"crash": True, "message": secret})

    raw_text = store.path.read_text(encoding="utf-8")
    assert secret not in raw_text
    assert ("hello " * 20).strip() not in raw_text

    events = store.read_events()
    assert len(events) == 3
    assert events[0]["event_type"] == "realtime.latency"

    summary = store.summary().to_dict()
    assert summary["event_count"] == 3
    assert summary["crash_count"] == 1
    assert summary["reconnect_count"] == 1
    assert summary["latency_p95_ms"]["latency_ms"] == 20
    assert summary["latency_p95_ms"]["reconnect_ms"] == 30


def test_telemetry_disabled_does_not_write(tmp_path: Path) -> None:
    store = LocalTelemetryStore(tmp_path / "disabled.jsonl", enabled=False)

    assert store.record("realtime.latency", {"latency_ms": 99}) is None
    assert not store.path.exists()

    summary = store.summary().to_dict()
    assert summary["enabled"] is False
    assert summary["event_count"] == 0


def test_telemetry_config_and_settings_are_user_data_paths(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "ATLAS_TELEMETRY_ENABLED=false",
                "ATLAS_TELEMETRY_PATH=metrics/atlas_metrics.jsonl",
                "ATLAS_TELEMETRY_MAX_EVENTS=42",
                "ATLAS_TELEMETRY_MAX_FILE_BYTES=8192",
            ]
        ),
        encoding="utf-8",
    )

    config = load_config(env_file=env_file)
    assert config.telemetry_enabled is False
    assert config.telemetry_path.endswith(
        "metrics\\atlas_metrics.jsonl"
    ) or config.telemetry_path.endswith("metrics/atlas_metrics.jsonl")
    assert config.telemetry_max_events == 42
    assert config.telemetry_max_file_bytes == 8192

    user_data_root = tmp_path / "user-data"
    resolved = resolve_user_data_config_paths(config, base_dir=user_data_root)
    assert Path(resolved.telemetry_path).is_relative_to(user_data_root)


def test_confirmation_lifecycle_records_local_metrics(tmp_path: Path) -> None:
    store = LocalTelemetryStore(tmp_path / "metrics.jsonl", clock=IncrementingClock())
    manager = ConfirmationManager(telemetry=store, clock=IncrementingClock())

    pending = manager.create_pending_action(
        "memory.manage",
        {"action": "delete_all", "text": "delete my private history " * 5},
        RiskLevel.HIGH,
        "High risk action.",
    )
    manager.approve(pending.action_id)

    summary = store.summary().to_dict()
    assert summary["confirmation_count"] == 2
    assert summary["event_type_counts"]["confirmation.pending"] == 1
    assert summary["event_type_counts"]["confirmation.approved"] == 1
    assert ("delete my private history " * 5).strip() not in store.path.read_text(encoding="utf-8")


def test_crash_reporting_records_local_metric(tmp_path: Path) -> None:
    store = LocalTelemetryStore(tmp_path / "crash_metrics.jsonl", clock=IncrementingClock())
    setup_logging("INFO", log_path=str(tmp_path / "atlas.log"), telemetry=store)

    try:
        raise RuntimeError("simulated crash token=secret-value")
    except RuntimeError:
        exc_type, exc_value, exc_traceback = sys.exc_info()
        assert exc_type is not None
        assert exc_value is not None
        sys.excepthook(exc_type, exc_value, exc_traceback)  # type: ignore[arg-type]

    summary = store.summary().to_dict()
    assert summary["crash_count"] == 1
    assert "secret-value" not in store.path.read_text(encoding="utf-8")


def test_diagnostics_export_includes_masked_telemetry_summary(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")
    config = resolve_user_data_config_paths(load_config(env_file=env_file), base_dir=tmp_path)
    config = replace(config, diagnostic_export_path=str(tmp_path / "diagnostics"))
    store = build_telemetry_store(config)
    store.record("realtime.latency", {"latency_ms": 44, "text": "sensitive user words " * 10})

    _plan, result = export_runtime_diagnostics(config, status={}, settings={})

    assert result.success
    bundle = json.loads(Path(result.export_path).read_text(encoding="utf-8"))
    assert bundle["telemetry"]["event_count"] == 1
    assert bundle["telemetry"]["latency_p95_ms"]["latency_ms"] == 44
    assert "sensitive user words sensitive user words" not in json.dumps(bundle)
