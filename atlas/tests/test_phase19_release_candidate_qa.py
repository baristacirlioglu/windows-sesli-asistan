"""Phase 19 tests: release candidate readiness and manual QA guardrails."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from atlas.app.config import AtlasConfig
from atlas.app.main import _parse_args, main
from atlas.packaging.readiness import (
    ReleaseReadinessStatus,
    build_release_readiness_report,
    run_release_readiness,
)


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


def test_release_readiness_defaults_are_fake_first_with_manual_gates(tmp_path: Path) -> None:
    config = make_config(
        settings_path=str(tmp_path / "atlas_settings.json"),
        memory_path=str(tmp_path / "atlas_memory.sqlite3"),
        diagnostic_export_path=str(tmp_path / "diagnostics"),
        telemetry_path=str(tmp_path / "atlas_telemetry.jsonl"),
        log_path=str(tmp_path / "atlas.log"),
    )

    report = build_release_readiness_report(config)
    checks = {check.check_id: check for check in report.checks}

    assert report.has_failures is False
    assert report.summary_label == "Ready for manual release QA"
    assert checks["safe_runtime_defaults"].status is ReleaseReadinessStatus.PASS
    assert checks["audio_readiness"].status is ReleaseReadinessStatus.PASS
    assert checks["manual_release_qa"].status is ReleaseReadinessStatus.MANUAL
    assert report.config_summary["has_openai_api_key"] is False
    assert any("Realtime" in step for step in report.manual_steps)


def test_release_readiness_fails_real_realtime_without_api_key(tmp_path: Path) -> None:
    config = make_config(
        settings_path=str(tmp_path / "atlas_settings.json"),
        realtime_enabled=True,
        realtime_mock_mode=False,
        openai_api_key=None,
    )

    report = build_release_readiness_report(config)
    realtime = {check.check_id: check for check in report.checks}["realtime_mode"]

    assert report.has_failures is True
    assert realtime.status is ReleaseReadinessStatus.FAIL
    assert "OPENAI_API_KEY" in realtime.message


def test_release_readiness_secret_scan_does_not_print_secret(tmp_path: Path, capsys) -> None:
    secret = "sk-" + ("x" * 20)
    settings_path = tmp_path / "atlas_settings.json"
    settings_path.write_text(f'{{"settings": {{"api_key": "{secret}"}}}}', encoding="utf-8")
    config = make_config(settings_path=str(settings_path))

    code = run_release_readiness(config)
    output = capsys.readouterr().out

    assert code == 2
    assert secret not in output
    assert "Secret boundary" in output


def test_release_readiness_cli_flag_is_accepted() -> None:
    args = _parse_args(["--release-readiness"])

    assert args.release_readiness is True


def test_release_readiness_main_uses_temp_fake_first_config(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("", encoding="utf-8")

    assert main(["--release-readiness"]) == 0


def test_release_readiness_real_audio_stays_manual_without_stream_probe(tmp_path: Path) -> None:
    config = replace(
        make_config(settings_path=str(tmp_path / "atlas_settings.json")),
        audio_fake_mode=False,
    )

    report = build_release_readiness_report(config)
    audio = {check.check_id: check for check in report.checks}["audio_readiness"]

    assert audio.status is ReleaseReadinessStatus.MANUAL
    assert "did not touch audio devices" not in audio.message
