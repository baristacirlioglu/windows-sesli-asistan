"""Phase 17 release hardening tests.

These tests stay fake-first: no real OpenAI API, audio device, desktop shell or
Windows Startup mutation is required.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import replace
from pathlib import Path
from unittest import mock

import pytest

from atlas.app.config import AtlasConfig, load_config, resolve_user_data_config_paths


def make_config(**overrides: object) -> AtlasConfig:
    values = {
        "openai_api_key": None,
        "model": "gpt-realtime-mini",
        "wake_word": "hey atlas",
        "wake_word_provider": "mock",
        "wake_word_cooldown_seconds": 2.0,
        "wake_word_confidence_threshold": 0.5,
        "log_level": "INFO",
        "confirm_high_risk": True,
    }
    values.update(overrides)
    return AtlasConfig(**values)


def test_frozen_user_data_root_uses_local_appdata(tmp_path, monkeypatch) -> None:
    from atlas.packaging import paths as paths_mod

    local_app_data = tmp_path / "LocalAppData"
    with (
        mock.patch.object(paths_mod, "_FROZEN", True),
        monkeypatch.context() as env,
    ):
        env.setenv("LOCALAPPDATA", str(local_app_data))
        env.delenv("ATLAS_USER_DATA_DIR", raising=False)
        assert paths_mod.user_data_root() == local_app_data / "Atlas"
        assert paths_mod.resolve_user_data_path("atlas_settings.json") == (
            local_app_data / "Atlas" / "atlas_settings.json"
        )


def test_user_data_dir_override_controls_frozen_and_dev_paths(tmp_path, monkeypatch) -> None:
    from atlas.packaging import paths as paths_mod

    override = tmp_path / "custom-data"
    monkeypatch.setenv("ATLAS_USER_DATA_DIR", str(override))
    assert paths_mod.user_data_root() == override
    assert paths_mod.env_file_path() == override / ".env"


def test_load_config_reads_relative_settings_path_next_to_env_file(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ATLAS_SETTINGS_PATH", raising=False)
    settings_path = tmp_path / "config" / "atlas_settings.json"
    settings_path.parent.mkdir()
    settings_path.write_text(
        json.dumps(
            {
                "schema_version": "atlas.settings.v1",
                "settings": {"memory_enabled": False},
            }
        ),
        encoding="utf-8",
    )
    env_file = tmp_path / ".env"
    env_file.write_text("ATLAS_SETTINGS_PATH=config/atlas_settings.json\n", encoding="utf-8")

    config = load_config(env_file)

    assert config.settings_path == str(settings_path)
    assert config.memory_enabled is False


def test_runtime_config_paths_resolve_to_user_data_base(tmp_path) -> None:
    config = resolve_user_data_config_paths(
        make_config(
            settings_path="atlas_settings.json",
            memory_path="atlas_memory.sqlite3",
            diagnostic_export_path="diagnostics",
            log_path="atlas.log",
            audit_log_path="audit/atlas_audit.jsonl",
        ),
        base_dir=tmp_path,
    )

    assert Path(config.settings_path) == tmp_path / "atlas_settings.json"
    assert Path(config.memory_path) == tmp_path / "atlas_memory.sqlite3"
    assert Path(config.diagnostic_export_path) == tmp_path / "diagnostics"
    assert Path(config.log_path or "") == tmp_path / "atlas.log"
    assert Path(config.audit_log_path or "") == tmp_path / "audit" / "atlas_audit.jsonl"


def test_runtime_config_keeps_memory_special_path(tmp_path) -> None:
    config = resolve_user_data_config_paths(make_config(memory_path=":memory:"), base_dir=tmp_path)

    assert config.memory_path == ":memory:"


def test_startup_shortcut_install_is_idempotent_without_real_shortcut_mutation(
    tmp_path,
    monkeypatch,
) -> None:
    from atlas.packaging import startup as startup_mod

    appdata = tmp_path / "Roaming"
    calls: list[startup_mod.StartupShortcutSpec] = []

    def fake_creator(spec: startup_mod.StartupShortcutSpec) -> Path:
        calls.append(spec)
        spec.shortcut_path.write_text("shortcut placeholder", encoding="utf-8")
        return spec.shortcut_path

    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.chdir(tmp_path)
    with mock.patch.object(startup_mod, "is_frozen", return_value=False):
        created = startup_mod.install_startup_shortcut(creator=fake_creator)
        unchanged = startup_mod.install_startup_shortcut(
            overwrite=False,
            creator=fake_creator,
        )

    assert created == unchanged
    assert len(calls) == 1
    assert calls[0].target_path == sys.executable
    assert calls[0].arguments == "-m atlas.app.main"
    assert calls[0].working_directory == str(tmp_path)


def test_startup_shortcut_remove_refuses_non_startup_path(tmp_path) -> None:
    from atlas.packaging import startup as startup_mod

    with mock.patch.object(startup_mod, "shortcut_path", return_value=tmp_path / "bad.lnk"):
        with pytest.raises(RuntimeError):
            startup_mod.remove_startup_shortcut()


def test_desktop_shell_dependency_missing_falls_back_or_errors_explicitly() -> None:
    from atlas.app.main import build_desktop_shell_adapter
    from atlas.ui.shell import DesktopShellBackend, DesktopShellUnavailable

    requested = make_config(
        desktop_shell_backend=DesktopShellBackend.PYSTRAY_PYWEBVIEW.value,
        desktop_shell_fallback_to_headless=True,
    )
    with mock.patch("atlas.ui.shell.importlib.util.find_spec", return_value=None):
        adapter = build_desktop_shell_adapter(requested)
        assert adapter.backend_id == DesktopShellBackend.HEADLESS.value

        with pytest.raises(DesktopShellUnavailable):
            build_desktop_shell_adapter(
                replace(requested, desktop_shell_fallback_to_headless=False)
            )


def test_optional_wake_word_and_speech_dependency_missing_uses_mock_fallback() -> None:
    from atlas.audio.wake_word import (
        MockWakeWordProvider,
        create_wake_word_provider,
        describe_wake_word_setup,
    )

    with mock.patch("atlas.audio.wake_word.importlib.util.find_spec", return_value=None):
        openwakeword = create_wake_word_provider(
            "openwakeword",
            "hey atlas",
            allow_mock_fallback=True,
        )
        vosk = create_wake_word_provider("vosk", "hey atlas", allow_mock_fallback=True)
        open_status = describe_wake_word_setup(make_config(wake_word_provider="openwakeword"))
        vosk_status = describe_wake_word_setup(make_config(wake_word_provider="vosk"))

    assert isinstance(openwakeword, MockWakeWordProvider)
    assert isinstance(vosk, MockWakeWordProvider)
    assert open_status.mock_fallback_active is True
    assert vosk_status.mock_fallback_active is True


def test_sounddevice_missing_does_not_affect_fake_release_audio_path() -> None:
    from atlas.audio.health import build_live_audio_checklist
    from atlas.audio.microphone import FakeMicrophoneInput, create_microphone_input
    from atlas.audio.speaker import FakeSpeakerOutput, create_speaker_output

    config = make_config(audio_fake_mode=True)

    assert isinstance(create_microphone_input(config), FakeMicrophoneInput)
    assert isinstance(create_speaker_output(config), FakeSpeakerOutput)
    assert build_live_audio_checklist(config).has_failures is False


def test_settings_and_diagnostics_do_not_persist_api_key_or_secret(tmp_path) -> None:
    from atlas.app.settings import read_settings_document, write_persistent_settings
    from atlas.ui.diagnostics import DiagnosticExporter

    fake_key = "sk-" + ("x" * 16)
    settings_path = tmp_path / "atlas_settings.json"
    export_path = tmp_path / "diagnostics" / "atlas-diagnostics.json"

    write_persistent_settings(
        settings_path,
        {"OPENAI_API_KEY": fake_key, "api_key": fake_key, "model_preset": "gpt_mini"},
    )
    document = read_settings_document(settings_path)
    settings = document["settings"]

    assert "OPENAI_API_KEY" not in settings
    assert "api_key" not in settings
    assert fake_key not in settings_path.read_text(encoding="utf-8")

    result = DiagnosticExporter().export(
        output_path=export_path,
        status={"api_key": fake_key},
        settings={"OPENAI_API_KEY": fake_key},
    )

    assert result.success
    export_text = export_path.read_text(encoding="utf-8")
    assert fake_key not in export_text
    assert "[REDACTED]" in export_text


def test_release_smoke_isolated_from_real_environment(monkeypatch) -> None:
    from atlas.packaging.smoke import run_release_smoke

    fake_key = "sk-" + ("x" * 16)
    monkeypatch.setenv("OPENAI_API_KEY", fake_key)

    assert run_release_smoke() == 0
    assert os.environ["OPENAI_API_KEY"] == fake_key
