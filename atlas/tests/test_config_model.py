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
