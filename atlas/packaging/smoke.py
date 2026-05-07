"""Release smoke-test helpers for source and frozen Atlas runs."""

from __future__ import annotations

import logging
import os
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from unittest import mock

logger = logging.getLogger(__name__)

_SMOKE_ENV_KEYS = (
    "OPENAI_API_KEY",
    "ATLAS_ENV_FILE",
    "ATLAS_SETTINGS_PATH",
    "ATLAS_LOG_PATH",
    "ATLAS_AUDIT_LOG_PATH",
    "ATLAS_MEMORY_PATH",
    "ATLAS_DIAGNOSTIC_EXPORT_PATH",
    "ATLAS_TELEMETRY_ENABLED",
    "ATLAS_TELEMETRY_PATH",
    "ATLAS_TELEMETRY_MAX_EVENTS",
    "ATLAS_TELEMETRY_MAX_FILE_BYTES",
    "ATLAS_MODEL",
    "ATLAS_MODEL_PRESET",
    "ATLAS_VOICE_INPUT_MODE",
    "ATLAS_DESKTOP_SHELL_BACKEND",
    "ATLAS_DESKTOP_SHELL_FALLBACK_TO_HEADLESS",
    "ATLAS_REALTIME_ENABLED",
    "ATLAS_REALTIME_MOCK_MODE",
    "ATLAS_AUDIO_FAKE_MODE",
    "ATLAS_AUDIO_INPUT_DEVICE",
    "ATLAS_AUDIO_OUTPUT_DEVICE",
    "ATLAS_WAKE_WORD_PROVIDER",
    "ATLAS_WAKE_WORD_MODEL_PATH",
)


@dataclass(frozen=True)
class ReleaseSmokeCheck:
    check_id: str
    detail: str


def run_release_smoke() -> int:
    """Execute the headless release smoke test and return 0 on success, 2 on failure."""
    checks: list[ReleaseSmokeCheck] = []
    errors: list[str] = []
    context: dict[str, object] = {}

    with tempfile.TemporaryDirectory(prefix="atlas-release-smoke-") as temp_name:
        temp_root = Path(temp_name)
        env_file = temp_root / ".env"
        env_file.write_text("", encoding="utf-8")
        smoke_env = {key: None for key in _SMOKE_ENV_KEYS}
        smoke_env["ATLAS_USER_DATA_DIR"] = str(temp_root)
        with _scoped_environment(smoke_env):
            _run_check(
                checks,
                errors,
                "config_load",
                lambda: _check_config_load(context, env_file, temp_root),
            )
            _run_check(checks, errors, "safe_defaults", lambda: _check_safe_defaults(context))
            _run_check(
                checks,
                errors,
                "user_data_paths",
                lambda: _check_user_data_paths(context, temp_root),
            )
            _run_check(
                checks,
                errors,
                "memory_path",
                lambda: _check_memory_service(context, temp_root),
            )
            _run_check(
                checks,
                errors,
                "diagnostics_path",
                lambda: _check_diagnostics_path(context, temp_root),
            )
            _run_check(
                checks,
                errors,
                "telemetry_path",
                lambda: _check_telemetry_path(context, temp_root),
            )
            _run_check(
                checks,
                errors,
                "desktop_shell_fallback",
                lambda: _check_desktop_shell_fallback(context),
            )
            _run_check(
                checks,
                errors,
                "optional_dependency_fallback",
                lambda: _check_optional_dependency_fallback(context),
            )
            _run_check(
                checks,
                errors,
                "no_api_key_startup",
                lambda: _check_no_api_key_startup(context),
            )
            _run_check(
                checks,
                errors,
                "no_secret_persistence",
                lambda: _check_no_secret_persistence(context),
            )
            _run_check(
                checks,
                errors,
                "startup_shortcut_paths",
                lambda: _check_startup_shortcut_paths(temp_root),
            )

    if errors:
        print(f"Atlas release smoke FAILED ({len(errors)} error(s)):", flush=True)
        for error in errors:
            print(f"  - {error}", flush=True)
            logger.error("release_smoke_error", extra={"error": error})
        return 2

    print("Atlas release smoke OK.", flush=True)
    for check in checks:
        print(f"  [OK] {check.check_id}: {check.detail}", flush=True)
    logger.info("release_smoke_passed", extra={"check_count": len(checks)})
    return 0


def _run_check(
    checks: list[ReleaseSmokeCheck],
    errors: list[str],
    check_id: str,
    callback: Callable[[], str],
) -> None:
    try:
        checks.append(ReleaseSmokeCheck(check_id, callback()))
    except Exception as exc:
        errors.append(f"{check_id}: {exc}")


def _check_config_load(context: dict[str, object], env_file: Path, temp_root: Path) -> str:
    from atlas.app.config import load_config, resolve_user_data_config_paths

    config = resolve_user_data_config_paths(
        load_config(env_file=env_file),
        base_dir=temp_root,
    )
    assert config.wake_word == "hey atlas"
    assert config.openai_api_key is None
    context["config"] = config
    return f"model={config.model}, settings={config.settings_path}"


def _check_safe_defaults(context: dict[str, object]) -> str:
    config = _config(context)
    assert config.model_preset == "gpt_mini"
    assert config.voice_input_mode == "wake_word"
    assert config.realtime_enabled is False
    assert config.realtime_mock_mode is True
    assert config.audio_fake_mode is True
    assert config.audio_input_device is None
    assert config.audio_output_device is None
    assert config.desktop_shell_backend == "headless"
    assert config.telemetry_enabled is True
    return "headless, fake audio, realtime mock mode"


def _check_user_data_paths(context: dict[str, object], temp_root: Path) -> str:
    from atlas.packaging.paths import bundle_root, is_frozen

    config = _config(context)
    paths = (
        Path(config.settings_path),
        Path(config.memory_path),
        Path(config.diagnostic_export_path),
        Path(config.telemetry_path),
        Path(config.log_path or temp_root / "atlas.log"),
    )
    for path in paths:
        _assert_inside(path, temp_root)
        if is_frozen():
            assert not _is_inside(path, bundle_root()), f"path writes into bundle: {path}"
    return str(temp_root)


def _check_memory_service(context: dict[str, object], temp_root: Path) -> str:
    from atlas.app.main import build_memory_service

    config = _config(context)
    memory = build_memory_service(config)
    try:
        assert memory.effective_enabled
        memory_path = Path(memory.status().path)
        _assert_inside(memory_path, temp_root)
    finally:
        memory.close()
    return config.memory_path


def _check_diagnostics_path(context: dict[str, object], temp_root: Path) -> str:
    from atlas.ui.diagnostics import build_diagnostic_export_plan

    config = _config(context)
    plan = build_diagnostic_export_plan(config)
    export_path = Path(plan.export_path)
    _assert_inside(export_path, temp_root)
    assert export_path.parent == Path(config.diagnostic_export_path)
    return plan.package_location


def _check_telemetry_path(context: dict[str, object], temp_root: Path) -> str:
    from atlas.app.telemetry import build_telemetry_store

    config = _config(context)
    store = build_telemetry_store(config)
    event = store.record(
        "release_smoke.metric",
        {"latency_ms": 12, "text": "secret token=abc123 should be previewed"},
    )
    assert event is not None
    telemetry_path = Path(config.telemetry_path)
    _assert_inside(telemetry_path, temp_root)
    telemetry_text = telemetry_path.read_text(encoding="utf-8")
    assert "abc123" not in telemetry_text
    summary = store.summary().to_dict()
    assert summary["event_count"] == 1
    assert summary["latency_p95_ms"]["latency_ms"] == 12

    disabled = replace(config, telemetry_enabled=False)
    disabled_store = build_telemetry_store(disabled)
    assert disabled_store.record("release_smoke.disabled", {"latency_ms": 99}) is None
    return str(telemetry_path)


def _check_desktop_shell_fallback(context: dict[str, object]) -> str:
    from atlas.app.main import build_desktop_shell_adapter
    from atlas.ui.shell import DesktopShellBackend, DesktopShellUnavailable

    config = _config(context)
    requested = replace(
        config,
        desktop_shell_backend=DesktopShellBackend.PYSTRAY_PYWEBVIEW.value,
        desktop_shell_fallback_to_headless=True,
    )
    with mock.patch("atlas.ui.shell.importlib.util.find_spec", return_value=None):
        adapter = build_desktop_shell_adapter(requested)
        assert getattr(adapter, "backend_id", None) == DesktopShellBackend.HEADLESS.value
        explicit = replace(requested, desktop_shell_fallback_to_headless=False)
        try:
            build_desktop_shell_adapter(explicit)
        except DesktopShellUnavailable:
            pass
        else:
            raise AssertionError("explicit missing desktop shell did not fail")
    return "missing pystray/pywebview falls back or errors explicitly"


def _check_optional_dependency_fallback(context: dict[str, object]) -> str:
    from atlas.audio.health import build_live_audio_checklist
    from atlas.audio.microphone import FakeMicrophoneInput, create_microphone_input
    from atlas.audio.speaker import FakeSpeakerOutput, create_speaker_output
    from atlas.audio.wake_word import MockWakeWordProvider, create_wake_word_provider

    config = _config(context)
    with mock.patch("atlas.audio.wake_word.importlib.util.find_spec", return_value=None):
        openwakeword = create_wake_word_provider(
            "openwakeword",
            config.wake_word,
            allow_mock_fallback=True,
        )
        vosk = create_wake_word_provider("vosk", config.wake_word, allow_mock_fallback=True)
    assert isinstance(openwakeword, MockWakeWordProvider)
    assert isinstance(vosk, MockWakeWordProvider)

    microphone = create_microphone_input(config)
    speaker = create_speaker_output(config)
    assert isinstance(microphone, FakeMicrophoneInput)
    assert isinstance(speaker, FakeSpeakerOutput)
    checklist = build_live_audio_checklist(config)
    assert not checklist.has_failures
    return "wake-word/speech missing -> mock; sounddevice not touched in fake mode"


def _check_no_api_key_startup(context: dict[str, object]) -> str:
    from atlas.app.lifecycle import AtlasLifecycle
    from atlas.app.main import build_default_registry, build_tool_bridge
    from atlas.audio.wake_word import MockWakeWordProvider, WakeWordListener

    config = _config(context)
    assert config.openai_api_key is None
    lifecycle = AtlasLifecycle()
    registry = build_default_registry()
    bridge = build_tool_bridge(registry=registry, config=config)
    assert bridge is not None
    provider = MockWakeWordProvider()
    listener = WakeWordListener(config=config, provider=provider, lifecycle=lifecycle)
    listener.start()
    try:
        event = provider.trigger()
        assert event is not None
    finally:
        listener.stop()
    return "no OPENAI_API_KEY and mock wake startup succeeded"


def _check_no_secret_persistence(context: dict[str, object]) -> str:
    from atlas.app.settings import read_settings_document, write_persistent_settings
    from atlas.ui.diagnostics import DiagnosticExporter

    config = _config(context)
    fake_key = "sk-" + ("x" * 16)
    write_persistent_settings(
        config.settings_path,
        {"OPENAI_API_KEY": fake_key, "api_key": fake_key, "model_preset": "gpt_mini"},
    )
    document = read_settings_document(config.settings_path)
    settings = document.get("settings", {})
    assert "OPENAI_API_KEY" not in settings
    assert "api_key" not in settings
    settings_text = Path(config.settings_path).read_text(encoding="utf-8")
    assert fake_key not in settings_text

    export_path = Path(config.diagnostic_export_path) / "smoke-diagnostics.json"
    result = DiagnosticExporter().export(
        output_path=export_path,
        status={"api_key": fake_key},
        settings={"OPENAI_API_KEY": fake_key, "model_preset": config.model_preset},
    )
    assert result.success
    export_text = export_path.read_text(encoding="utf-8")
    assert fake_key not in export_text
    assert "[REDACTED]" in export_text
    return "settings and diagnostics mask/ignore API key fields"


def _check_startup_shortcut_paths(temp_root: Path) -> str:
    from atlas.packaging import startup as startup_mod

    appdata = temp_root / "Roaming"
    with mock.patch.dict(os.environ, {"APPDATA": str(appdata)}):
        spec = startup_mod.startup_shortcut_spec()
    assert spec.shortcut_path.name == "Atlas Assistant.lnk"
    _assert_inside(spec.shortcut_path, appdata)
    assert spec.target_path
    assert spec.working_directory
    if not startup_mod.is_frozen():
        assert spec.arguments == "-m atlas.app.main"
    return f"target={spec.target_path}, args={spec.arguments or 'none'}"


def _config(context: dict[str, object]):
    config = context.get("config")
    assert config is not None, "config not loaded"
    return config


def _assert_inside(path: Path, root: Path) -> None:
    assert _is_inside(path, root), f"{path} is not inside {root}"


def _is_inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


@contextmanager
def _scoped_environment(values: dict[str, str | None]) -> Iterator[None]:
    previous = {key: os.environ.get(key) for key in values}
    try:
        for key, value in values.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
