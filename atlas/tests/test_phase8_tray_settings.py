from __future__ import annotations

import json
from datetime import UTC, datetime

from atlas.app.config import AtlasConfig, load_config
from atlas.app.lifecycle import AtlasLifecycle, AtlasState
from atlas.app.settings import SETTINGS_SCHEMA_VERSION, write_persistent_settings
from atlas.audio.devices import (
    AudioDeviceCatalog,
    AudioDeviceDirection,
    AudioDeviceViewModel,
    HeadlessAudioDeviceEnumerator,
)
from atlas.ui.diagnostics import (
    DiagnosticExporter,
    DiagnosticExportLimits,
    build_diagnostic_export_plan,
)
from atlas.ui.settings import HeadlessSettingsUI, SettingsController
from atlas.ui.shell import (
    PHASE8_DESKTOP_SHELL_DECISION,
    DesktopShellBackend,
    HeadlessDesktopShellAdapter,
    create_desktop_shell_adapter,
)
from atlas.ui.status import TrayIndicator, TrayQuickAction
from atlas.ui.tray import TrayApp


def make_config(settings_path: str = "atlas_settings.json") -> AtlasConfig:
    return AtlasConfig(
        openai_api_key=None,
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        confirm_high_risk=True,
        settings_path=settings_path,
    )


def test_persisted_settings_override_dotenv_but_not_process_env(tmp_path, monkeypatch) -> None:
    settings_path = tmp_path / "atlas_settings.json"
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            (
                f"ATLAS_SETTINGS_PATH={settings_path}",
                "ATLAS_MODEL=gpt-realtime-mini",
                "ATLAS_MEMORY_ENABLED=true",
                "ATLAS_AUDIO_INPUT_DEVICE=Dotenv Mic",
            )
        ),
        encoding="utf-8",
    )
    write_persistent_settings(
        settings_path,
        {
            "model": "gpt-realtime-1.5",
            "memory_enabled": False,
            "audio_input_device": "Settings Mic",
            "confirmation_timeout_seconds": 45,
        },
    )

    config = load_config(env_file)

    assert config.model == "gpt-realtime-1.5"
    assert config.memory_enabled is False
    assert config.audio_input_device == "Settings Mic"
    assert config.confirmation_timeout_seconds == 45

    monkeypatch.setenv("ATLAS_MODEL", "process-model")

    process_override = load_config(env_file)

    assert process_override.model == "process-model"


def test_settings_controller_saves_supported_non_secret_settings(tmp_path) -> None:
    settings_path = tmp_path / "atlas_settings.json"
    config = make_config(str(settings_path))
    ui = HeadlessSettingsUI()
    controller = SettingsController(config, ui=ui)

    result = controller.save(
        {
            "model": "gpt-realtime-1.5",
            "wake_word_provider": "openwakeword",
            "audio_input_device": "Fake Microphone",
            "audio_output_device": "Fake Speaker",
            "memory_enabled": False,
            "confirm_high_risk": False,
            "confirmation_timeout_seconds": 60,
            "diagnostic_max_total_bytes": 4096,
        }
    )
    document = json.loads(settings_path.read_text(encoding="utf-8"))

    assert result.success is True
    assert ui.latest_view is not None
    assert ui.latest_view.wake_word_provider == "openwakeword"
    assert document["schema_version"] == SETTINGS_SCHEMA_VERSION
    assert "OPENAI_API_KEY" not in json.dumps(document)
    assert document["settings"]["memory_enabled"] is False
    assert document["settings"]["confirm_high_risk"] is False


def test_settings_view_includes_deterministic_audio_device_catalog(tmp_path) -> None:
    settings_path = tmp_path / "atlas_settings.json"
    catalog = AudioDeviceCatalog(
        input_devices=(
            AudioDeviceViewModel(
                device_id="mic-1",
                name="Studio Mic",
                direction=AudioDeviceDirection.INPUT,
                max_input_channels=1,
            ),
        ),
        output_devices=(
            AudioDeviceViewModel(
                device_id="speaker-1",
                name="Desk Speakers",
                direction=AudioDeviceDirection.OUTPUT,
                max_output_channels=2,
            ),
        ),
    )
    controller = SettingsController(
        make_config(str(settings_path)),
        device_enumerator=HeadlessAudioDeviceEnumerator(catalog),
    )

    view = controller.load_view()

    assert view.audio_input_devices[0].device_id == "mic-1"
    assert view.audio_output_devices[0].name == "Desk Speakers"
    assert view.audio_device_error is None


def test_settings_controller_rejects_unknown_provider_without_writing(tmp_path) -> None:
    settings_path = tmp_path / "atlas_settings.json"
    controller = SettingsController(make_config(str(settings_path)))

    result = controller.save({"wake_word_provider": "internet_provider"})

    assert result.success is False
    assert not settings_path.exists()


def test_tray_status_tracks_lifecycle_and_exposes_quick_actions() -> None:
    config = make_config()
    lifecycle = AtlasLifecycle()
    tray = TrayApp()
    last_error: str | None = None
    listener_running = False

    tray.bind_lifecycle(
        lifecycle,
        config,
        wake_word_listening=lambda: listener_running,
        last_error=lambda: last_error,
    )

    listener_running = True
    lifecycle.start_wake_word_listening()

    assert tray.status.indicator is TrayIndicator.LISTENING
    assert tray.status.wake_word_listening is True
    assert tray.status.message == "Listening for 'hey atlas'"
    assert tray.trigger_quick_action(TrayQuickAction.SLEEP.value).accepted is True
    assert tray.trigger_quick_action(TrayQuickAction.WAKE.value).accepted is False

    lifecycle.wake_word_detected()

    assert tray.status.indicator is TrayIndicator.ACTIVE

    last_error = "Fake transport failed"
    tray.sync_from_runtime(state=lifecycle.state, config=config, last_error=last_error)

    assert tray.status.indicator is TrayIndicator.ERROR
    assert tray.status.last_error == "Fake transport failed"


def test_desktop_shell_boundary_stays_headless_until_optional_windows_adapter() -> None:
    shell = create_desktop_shell_adapter()
    assert isinstance(shell, HeadlessDesktopShellAdapter)
    assert shell.backend_id == DesktopShellBackend.HEADLESS.value
    assert PHASE8_DESKTOP_SHELL_DECISION.tray_library == "pystray"
    assert PHASE8_DESKTOP_SHELL_DECISION.window_library == "pywebview"

    tray = TrayApp(shell_adapter=shell)
    tray.start()
    tray.sync_from_runtime(state=AtlasState.LISTENING, config=make_config())
    tray.stop()

    assert shell.running is False
    assert shell.status_snapshots[-1].indicator is TrayIndicator.LISTENING


def test_diagnostic_export_is_bounded_and_masks_sensitive_log_content(tmp_path) -> None:
    log_path = tmp_path / "atlas.log"
    export_path = tmp_path / "diagnostics" / "bundle.json"
    log_path.write_text(
        "start\napi_key=sk-testsecret123\n" + ("A" * 200) + "\nBearer abcdefghijklmnopqrstuvwxyz\n",
        encoding="utf-8",
    )
    exporter = DiagnosticExporter(
        limits=DiagnosticExportLimits(max_files=1, max_file_bytes=128, max_total_bytes=160),
        clock=lambda: datetime(2026, 5, 5, 9, 0, tzinfo=UTC),
    )

    result = exporter.export(
        output_path=export_path,
        log_paths=[log_path],
        status={"state": AtlasState.ACTIVE.value, "api_key": "sk-testsecret123"},
        settings={"model": "gpt-realtime-mini", "token": "secret-token-value"},
    )
    payload = json.loads(export_path.read_text(encoding="utf-8"))
    serialized = json.dumps(payload, sort_keys=True)

    assert result.success is True
    assert result.truncated is True
    assert result.included_bytes <= 160
    assert payload["schema_version"] == "atlas.diagnostics.v1"
    assert payload["created_at_utc"] == "2026-05-05T09:00:00Z"
    assert "sk-testsecret123" not in serialized
    assert "secret-token-value" not in serialized
    assert payload["status"]["api_key"] == "[REDACTED]"
    assert payload["settings"]["token"] == "[REDACTED]"


def test_diagnostic_plan_discovers_sources_and_uses_package_location(tmp_path) -> None:
    audit_log = tmp_path / "atlas.audit.jsonl"
    extra_log = tmp_path / "atlas.log"
    export_dir = tmp_path / "packages"
    audit_log.write_text("audit event\n", encoding="utf-8")
    extra_log.write_text("runtime event\n", encoding="utf-8")
    config = AtlasConfig(
        openai_api_key=None,
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        confirm_high_risk=True,
        audit_log_path=str(audit_log),
        diagnostic_export_path=str(export_dir),
    )

    plan = build_diagnostic_export_plan(
        config,
        clock=lambda: datetime(2026, 5, 5, 9, 1, tzinfo=UTC),
        extra_log_paths=[extra_log],
    )
    exporter = DiagnosticExporter(
        limits=plan.limits, clock=lambda: datetime(2026, 5, 5, 9, 1, tzinfo=UTC)
    )
    result = exporter.export(output_path=plan.export_path, log_sources=plan.log_sources)

    assert plan.package_location == str(export_dir)
    assert plan.export_path.endswith("atlas-diagnostics-20260505T090100Z.json")
    assert [source.source_id for source in plan.log_sources] == ["audit_log", "extra_log_1"]
    assert result.success is True
    assert result.package_location == str(export_dir)
