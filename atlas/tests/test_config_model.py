from __future__ import annotations

from atlas.app.config import load_config
from atlas.app.control_plane import DEFAULT_VOICE_INPUT_MODE


def test_load_config_defaults_to_realtime_mini_for_test_branch(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ATLAS_MODEL", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")

    config = load_config(env_file)

    assert config.model == "gpt-realtime-mini"
    assert config.model_preset == "gpt_mini"
    assert config.voice_input_mode == DEFAULT_VOICE_INPUT_MODE
    assert config.push_to_talk_hotkey == "ctrl+space"


def test_load_config_reads_safe_model_preset_override(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.delenv("ATLAS_MODEL", raising=False)
    monkeypatch.delenv("ATLAS_MODEL_PRESET", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("ATLAS_MODEL_PRESET=gpt_1_5\n", encoding="utf-8")

    config = load_config(env_file)

    assert config.model == "gpt-realtime-1.5"
    assert config.model_preset == "gpt_1_5"


def test_load_config_keeps_developer_model_override_for_env_files(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.delenv("ATLAS_MODEL", raising=False)
    monkeypatch.delenv("ATLAS_MODEL_PRESET", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("ATLAS_MODEL=gpt-test-frozen\n", encoding="utf-8")

    config = load_config(env_file)

    assert config.model == "gpt-test-frozen"
    assert config.model_preset is None


def test_load_config_reads_voice_input_control_plane_settings(
    tmp_path,
    monkeypatch,
) -> None:
    for key in (
        "ATLAS_VOICE_INPUT_MODE",
        "ATLAS_PUSH_TO_TALK_HOTKEY",
        "ATLAS_PUSH_TO_TALK_TOGGLE",
    ):
        monkeypatch.delenv(key, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            (
                "ATLAS_VOICE_INPUT_MODE=push_to_talk_toggle",
                "ATLAS_PUSH_TO_TALK_HOTKEY=ctrl+shift+space",
            )
        ),
        encoding="utf-8",
    )

    config = load_config(env_file)

    assert config.voice_input_mode == "push_to_talk_toggle"
    assert config.push_to_talk_hotkey == "ctrl+shift+space"
    assert config.push_to_talk_toggle is True


def test_load_config_falls_back_for_invalid_voice_input_mode(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.delenv("ATLAS_VOICE_INPUT_MODE", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("ATLAS_VOICE_INPUT_MODE=always_listen\n", encoding="utf-8")

    config = load_config(env_file)

    assert config.voice_input_mode == "wake_word"


def test_load_config_reads_realtime_latency_settings(tmp_path, monkeypatch) -> None:
    for key in (
        "ATLAS_REALTIME_PRECONNECT",
        "ATLAS_REALTIME_WAKE_SESSION_IDLE_TIMEOUT_SECONDS",
        "ATLAS_REALTIME_RECEIVE_TIMEOUT_SECONDS",
        "ATLAS_REALTIME_TURN_DETECTION",
        "ATLAS_REALTIME_VAD_THRESHOLD",
        "ATLAS_REALTIME_VAD_PREFIX_PADDING_MS",
        "ATLAS_REALTIME_VAD_SILENCE_DURATION_MS",
        "ATLAS_REALTIME_INPUT_TRANSCRIPTION_LANGUAGE",
    ):
        monkeypatch.delenv(key, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            (
                "ATLAS_REALTIME_PRECONNECT=false",
                "ATLAS_REALTIME_WAKE_SESSION_IDLE_TIMEOUT_SECONDS=4.5",
                "ATLAS_REALTIME_RECEIVE_TIMEOUT_SECONDS=0.004",
                "ATLAS_REALTIME_TURN_DETECTION=semantic_vad",
                "ATLAS_REALTIME_VAD_THRESHOLD=0.7",
                "ATLAS_REALTIME_VAD_PREFIX_PADDING_MS=90",
                "ATLAS_REALTIME_VAD_SILENCE_DURATION_MS=250",
                "ATLAS_REALTIME_INPUT_TRANSCRIPTION_LANGUAGE=tr",
            )
        ),
        encoding="utf-8",
    )

    config = load_config(env_file)

    assert config.realtime_preconnect is False
    assert config.realtime_wake_session_idle_timeout_seconds == 4.5
    assert config.realtime_receive_timeout_seconds == 0.004
    assert config.realtime_turn_detection == "semantic_vad"
    assert config.realtime_vad_threshold == 0.7
    assert config.realtime_vad_prefix_padding_ms == 90
    assert config.realtime_vad_silence_duration_ms == 250
    assert config.realtime_input_transcription_language == "tr"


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


def test_load_config_reads_phase7_memory_settings(tmp_path, monkeypatch) -> None:
    for key in (
        "ATLAS_MEMORY_ENABLED",
        "ATLAS_MEMORY_PATH",
        "ATLAS_MEMORY_RECORD_COMMAND_HISTORY",
        "ATLAS_MEMORY_RECORD_CONVERSATION_SUMMARIES",
    ):
        monkeypatch.delenv(key, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            (
                "ATLAS_MEMORY_ENABLED=false",
                "ATLAS_MEMORY_PATH=data/memory.sqlite3",
                "ATLAS_MEMORY_RECORD_COMMAND_HISTORY=false",
                "ATLAS_MEMORY_RECORD_CONVERSATION_SUMMARIES=false",
            )
        ),
        encoding="utf-8",
    )

    config = load_config(env_file)

    assert config.memory_enabled is False
    assert config.memory_path == "data/memory.sqlite3"
    assert config.memory_record_command_history is False
    assert config.memory_record_conversation_summaries is False
