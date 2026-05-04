from __future__ import annotations

from atlas.app.config import load_config


def test_load_config_defaults_to_realtime_mini_for_test_branch(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ATLAS_MODEL", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")

    config = load_config(env_file)

    assert config.model == "gpt-realtime-mini"


def test_load_config_allows_production_near_realtime_model_override(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.delenv("ATLAS_MODEL", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("ATLAS_MODEL=gpt-realtime-1.5\n", encoding="utf-8")

    config = load_config(env_file)

    assert config.model == "gpt-realtime-1.5"


def test_load_config_reads_phase6_confirmation_and_audit_settings(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.delenv("ATLAS_CONFIRMATION_TIMEOUT_SECONDS", raising=False)
    monkeypatch.delenv("ATLAS_AUDIT_LOG_PATH", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "ATLAS_CONFIRMATION_TIMEOUT_SECONDS=12\nATLAS_AUDIT_LOG_PATH=logs/audit.jsonl\n",
        encoding="utf-8",
    )

    config = load_config(env_file)

    assert config.confirmation_timeout_seconds == 12
    assert config.audit_log_path == "logs/audit.jsonl"
