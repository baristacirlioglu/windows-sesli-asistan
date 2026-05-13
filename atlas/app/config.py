from __future__ import annotations

import logging
import os
from dataclasses import dataclass, replace
from pathlib import Path

from atlas.app.control_plane import (
    DEFAULT_MODEL,
    DEFAULT_MODEL_PRESET,
    DEFAULT_PUSH_TO_TALK_HOTKEY,
    DEFAULT_VOICE_INPUT_MODE,
    model_for_preset,
    model_preset_for_model,
    normalize_model_preset,
    normalize_voice_input_mode,
)
from atlas.app.settings import DEFAULT_SETTINGS_PATH, read_persistent_settings
from atlas.app.telemetry import DEFAULT_TELEMETRY_PATH

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AtlasConfig:
    openai_api_key: str | None
    model: str
    wake_word: str
    wake_word_provider: str
    wake_word_cooldown_seconds: float
    wake_word_confidence_threshold: float
    log_level: str
    confirm_high_risk: bool = False
    model_preset: str | None = DEFAULT_MODEL_PRESET
    voice_input_mode: str = DEFAULT_VOICE_INPUT_MODE
    push_to_talk_hotkey: str = DEFAULT_PUSH_TO_TALK_HOTKEY
    push_to_talk_toggle: bool = False
    log_path: str | None = "atlas.log"
    settings_path: str = DEFAULT_SETTINGS_PATH
    confirmation_timeout_seconds: float = 30.0
    audit_log_path: str | None = None
    wake_word_model_path: str | None = None
    wake_word_inference_framework: str = "onnx"
    wake_word_allow_mock_fallback: bool = True
    realtime_enabled: bool = False
    realtime_preconnect: bool = False
    realtime_wake_session_idle_timeout_seconds: float = 15.0
    realtime_url: str = "wss://api.openai.com/v1/realtime"
    realtime_connect_timeout_seconds: float = 10.0
    realtime_receive_timeout_seconds: float = 0.001
    realtime_close_timeout_seconds: float = 5.0
    realtime_reconnect_max_attempts: int = 0
    realtime_reconnect_backoff_seconds: float = 0.0
    realtime_turn_detection: str = "server_vad"
    realtime_vad_threshold: float = 0.5
    realtime_vad_prefix_padding_ms: int = 150
    realtime_vad_silence_duration_ms: int = 300
    realtime_semantic_vad_eagerness: str = "high"
    realtime_input_transcription_enabled: bool = True
    realtime_input_transcription_model: str = "gpt-4o-mini-transcribe"
    realtime_input_transcription_language: str = "tr"
    realtime_input_transcription_prompt: str | None = (
        "Turkce konusmalari, Windows komutlarini, uygulama adlarini ve Atlas adini net yaz."
    )
    realtime_mock_mode: bool = True
    audio_sample_rate: int = 24000
    audio_channels: int = 1
    audio_sample_width: int = 2
    audio_frame_duration_ms: int = 20
    audio_buffer_frames: int = 50
    audio_output_jitter_buffer_ms: int = 180
    audio_input_device: str | None = None
    audio_output_device: str | None = None
    audio_fake_mode: bool = True
    memory_enabled: bool = True
    memory_path: str = "atlas_memory.sqlite3"
    memory_record_command_history: bool = True
    memory_record_conversation_summaries: bool = True
    diagnostic_export_path: str = "diagnostics"
    diagnostic_max_files: int = 20
    diagnostic_max_file_bytes: int = 65536
    diagnostic_max_total_bytes: int = 262144
    telemetry_enabled: bool = True
    telemetry_path: str = DEFAULT_TELEMETRY_PATH
    telemetry_max_events: int = 1000
    telemetry_max_file_bytes: int = 262144
    screen_context_enabled: bool = False
    screen_capture_provider: str = "fake"
    uia_enabled: bool = True
    ocr_provider: str = "fake"
    screen_observe_interval_ms: int = 1000
    screen_max_frame_bytes: int = 262144
    screen_max_text_blocks: int = 20
    screen_max_metadata_items: int = 50
    uia_max_elements: int = 50
    ui_inspect_max_candidates: int = 5
    desktop_shell_backend: str = "headless"
    desktop_shell_fallback_to_headless: bool = True
    assistant_window_on_start: bool = False


def load_config(env_file: str | Path | None = None) -> AtlasConfig:
    env_path = Path(env_file) if env_file else Path.cwd() / ".env"
    file_values = _read_dotenv(env_path)
    default_settings_path = (
        env_path.with_name(DEFAULT_SETTINGS_PATH)
        if env_file
        else Path.cwd() / DEFAULT_SETTINGS_PATH
    )
    settings_path = _resolve_settings_path(
        _get_env_or_file_value("ATLAS_SETTINGS_PATH", file_values),
        default_path=default_settings_path,
        env_path=env_path if env_file else None,
    )
    settings_values = read_persistent_settings(settings_path)
    model, model_preset = _resolve_model_settings(file_values, settings_values)
    voice_input_mode = normalize_voice_input_mode(
        _get_value("ATLAS_VOICE_INPUT_MODE", file_values, settings_values)
    )

    config = AtlasConfig(
        openai_api_key=_get_env_or_file_value("OPENAI_API_KEY", file_values) or None,
        settings_path=settings_path,
        model=model,
        model_preset=model_preset,
        voice_input_mode=voice_input_mode,
        push_to_talk_hotkey=(
            _get_value("ATLAS_PUSH_TO_TALK_HOTKEY", file_values, settings_values)
            or DEFAULT_PUSH_TO_TALK_HOTKEY
        ),
        push_to_talk_toggle=_parse_bool(
            _get_value("ATLAS_PUSH_TO_TALK_TOGGLE", file_values, settings_values),
            default=voice_input_mode == "push_to_talk_toggle",
        ),
        wake_word=_get_value("ATLAS_WAKE_WORD", file_values, settings_values) or "hey atlas",
        wake_word_provider=(
            _get_value("ATLAS_WAKE_WORD_PROVIDER", file_values, settings_values) or "mock"
        ),
        wake_word_cooldown_seconds=_parse_float(
            _get_value("ATLAS_WAKE_WORD_COOLDOWN_SECONDS", file_values, settings_values),
            default=2.0,
        ),
        wake_word_confidence_threshold=_parse_float(
            _get_value("ATLAS_WAKE_WORD_CONFIDENCE_THRESHOLD", file_values, settings_values),
            default=0.5,
        ),
        wake_word_model_path=_get_value("ATLAS_WAKE_WORD_MODEL_PATH", file_values, settings_values)
        or None,
        wake_word_inference_framework=(
            _get_value("ATLAS_WAKE_WORD_INFERENCE_FRAMEWORK", file_values, settings_values)
            or "onnx"
        ).casefold(),
        wake_word_allow_mock_fallback=_parse_bool(
            _get_value("ATLAS_WAKE_WORD_ALLOW_MOCK_FALLBACK", file_values, settings_values),
            default=True,
        ),
        log_level=(_get_value("ATLAS_LOG_LEVEL", file_values, settings_values) or "INFO").upper(),
        log_path=_get_value("ATLAS_LOG_PATH", file_values, settings_values) or "atlas.log",
        confirm_high_risk=_parse_bool(
            _get_value("ATLAS_CONFIRM_HIGH_RISK", file_values, settings_values),
            default=False,
        ),
        confirmation_timeout_seconds=_parse_float(
            _get_value("ATLAS_CONFIRMATION_TIMEOUT_SECONDS", file_values, settings_values),
            default=30.0,
        ),
        audit_log_path=_get_value("ATLAS_AUDIT_LOG_PATH", file_values, settings_values) or None,
        realtime_enabled=_parse_bool(
            _get_value("ATLAS_REALTIME_ENABLED", file_values, settings_values),
            default=False,
        ),
        realtime_preconnect=_parse_bool(
            _get_value("ATLAS_REALTIME_PRECONNECT", file_values, settings_values),
            default=False,
        ),
        realtime_wake_session_idle_timeout_seconds=_parse_float(
            _get_value(
                "ATLAS_REALTIME_WAKE_SESSION_IDLE_TIMEOUT_SECONDS",
                file_values,
                settings_values,
            ),
            default=15.0,
        ),
        realtime_url=_get_value("ATLAS_REALTIME_URL", file_values, settings_values)
        or "wss://api.openai.com/v1/realtime",
        realtime_connect_timeout_seconds=_parse_float(
            _get_value("ATLAS_REALTIME_CONNECT_TIMEOUT_SECONDS", file_values, settings_values),
            default=10.0,
        ),
        realtime_receive_timeout_seconds=_parse_float(
            _get_value("ATLAS_REALTIME_RECEIVE_TIMEOUT_SECONDS", file_values, settings_values),
            default=0.001,
        ),
        realtime_close_timeout_seconds=_parse_float(
            _get_value("ATLAS_REALTIME_CLOSE_TIMEOUT_SECONDS", file_values, settings_values),
            default=5.0,
        ),
        realtime_reconnect_max_attempts=_parse_int(
            _get_value("ATLAS_REALTIME_RECONNECT_MAX_ATTEMPTS", file_values, settings_values),
            default=0,
        ),
        realtime_reconnect_backoff_seconds=_parse_float(
            _get_value("ATLAS_REALTIME_RECONNECT_BACKOFF_SECONDS", file_values, settings_values),
            default=0.0,
        ),
        realtime_turn_detection=(
            _get_value("ATLAS_REALTIME_TURN_DETECTION", file_values, settings_values)
            or "server_vad"
        ).casefold(),
        realtime_vad_threshold=_parse_float(
            _get_value("ATLAS_REALTIME_VAD_THRESHOLD", file_values, settings_values),
            default=0.5,
        ),
        realtime_vad_prefix_padding_ms=_parse_int(
            _get_value("ATLAS_REALTIME_VAD_PREFIX_PADDING_MS", file_values, settings_values),
            default=150,
        ),
        realtime_vad_silence_duration_ms=_parse_int(
            _get_value("ATLAS_REALTIME_VAD_SILENCE_DURATION_MS", file_values, settings_values),
            default=300,
        ),
        realtime_semantic_vad_eagerness=(
            _get_value("ATLAS_REALTIME_SEMANTIC_VAD_EAGERNESS", file_values, settings_values)
            or "high"
        ).casefold(),
        realtime_input_transcription_enabled=_parse_bool(
            _get_value(
                "ATLAS_REALTIME_INPUT_TRANSCRIPTION_ENABLED",
                file_values,
                settings_values,
            ),
            default=True,
        ),
        realtime_input_transcription_model=(
            _get_value(
                "ATLAS_REALTIME_INPUT_TRANSCRIPTION_MODEL",
                file_values,
                settings_values,
            )
            or "gpt-4o-mini-transcribe"
        ),
        realtime_input_transcription_language=(
            _get_value(
                "ATLAS_REALTIME_INPUT_TRANSCRIPTION_LANGUAGE",
                file_values,
                settings_values,
            )
            or "tr"
        ),
        realtime_input_transcription_prompt=(
            _get_value(
                "ATLAS_REALTIME_INPUT_TRANSCRIPTION_PROMPT",
                file_values,
                settings_values,
            )
            or "Turkce konusmalari, Windows komutlarini, uygulama adlarini ve Atlas adini net yaz."
        ),
        realtime_mock_mode=_parse_bool(
            _get_value("ATLAS_REALTIME_MOCK_MODE", file_values, settings_values),
            default=True,
        ),
        audio_sample_rate=_parse_int(
            _get_value("ATLAS_AUDIO_SAMPLE_RATE", file_values, settings_values),
            default=24000,
        ),
        audio_channels=_parse_int(
            _get_value("ATLAS_AUDIO_CHANNELS", file_values, settings_values),
            default=1,
        ),
        audio_sample_width=_parse_int(
            _get_value("ATLAS_AUDIO_SAMPLE_WIDTH", file_values, settings_values),
            default=2,
        ),
        audio_frame_duration_ms=_parse_int(
            _get_value("ATLAS_AUDIO_FRAME_DURATION_MS", file_values, settings_values),
            default=20,
        ),
        audio_buffer_frames=_parse_int(
            _get_value("ATLAS_AUDIO_BUFFER_FRAMES", file_values, settings_values),
            default=50,
        ),
        audio_output_jitter_buffer_ms=_parse_int(
            _get_value("ATLAS_AUDIO_OUTPUT_JITTER_BUFFER_MS", file_values, settings_values),
            default=180,
        ),
        audio_input_device=_get_value("ATLAS_AUDIO_INPUT_DEVICE", file_values, settings_values)
        or None,
        audio_output_device=_get_value("ATLAS_AUDIO_OUTPUT_DEVICE", file_values, settings_values)
        or None,
        audio_fake_mode=_parse_bool(
            _get_value("ATLAS_AUDIO_FAKE_MODE", file_values, settings_values),
            default=True,
        ),
        memory_enabled=_parse_bool(
            _get_value("ATLAS_MEMORY_ENABLED", file_values, settings_values),
            default=True,
        ),
        memory_path=_get_value("ATLAS_MEMORY_PATH", file_values, settings_values)
        or "atlas_memory.sqlite3",
        memory_record_command_history=_parse_bool(
            _get_value("ATLAS_MEMORY_RECORD_COMMAND_HISTORY", file_values, settings_values),
            default=True,
        ),
        memory_record_conversation_summaries=_parse_bool(
            _get_value(
                "ATLAS_MEMORY_RECORD_CONVERSATION_SUMMARIES",
                file_values,
                settings_values,
            ),
            default=True,
        ),
        diagnostic_export_path=_get_value(
            "ATLAS_DIAGNOSTIC_EXPORT_PATH",
            file_values,
            settings_values,
        )
        or "diagnostics",
        diagnostic_max_files=_parse_int(
            _get_value("ATLAS_DIAGNOSTIC_MAX_FILES", file_values, settings_values),
            default=20,
        ),
        diagnostic_max_file_bytes=_parse_int(
            _get_value("ATLAS_DIAGNOSTIC_MAX_FILE_BYTES", file_values, settings_values),
            default=65536,
        ),
        diagnostic_max_total_bytes=_parse_int(
            _get_value("ATLAS_DIAGNOSTIC_MAX_TOTAL_BYTES", file_values, settings_values),
            default=262144,
        ),
        telemetry_enabled=_parse_bool(
            _get_value("ATLAS_TELEMETRY_ENABLED", file_values, settings_values),
            default=True,
        ),
        telemetry_path=_get_value("ATLAS_TELEMETRY_PATH", file_values, settings_values)
        or DEFAULT_TELEMETRY_PATH,
        telemetry_max_events=_parse_int(
            _get_value("ATLAS_TELEMETRY_MAX_EVENTS", file_values, settings_values),
            default=1000,
        ),
        telemetry_max_file_bytes=_parse_int(
            _get_value("ATLAS_TELEMETRY_MAX_FILE_BYTES", file_values, settings_values),
            default=262144,
        ),
        screen_context_enabled=_parse_bool(
            _get_value("ATLAS_SCREEN_CONTEXT_ENABLED", file_values, settings_values),
            default=False,
        ),
        screen_capture_provider=(
            _get_value("ATLAS_SCREEN_CAPTURE_PROVIDER", file_values, settings_values) or "fake"
        ).casefold(),
        uia_enabled=_parse_bool(
            _get_value("ATLAS_UIA_ENABLED", file_values, settings_values),
            default=True,
        ),
        ocr_provider=(_get_value("ATLAS_OCR_PROVIDER", file_values, settings_values) or "fake")
        .strip()
        .casefold(),
        screen_observe_interval_ms=_parse_int(
            _get_value("ATLAS_SCREEN_OBSERVE_INTERVAL_MS", file_values, settings_values),
            default=1000,
        ),
        screen_max_frame_bytes=_parse_int(
            _get_value("ATLAS_SCREEN_MAX_FRAME_BYTES", file_values, settings_values),
            default=262144,
        ),
        screen_max_text_blocks=_parse_int(
            _get_value("ATLAS_SCREEN_MAX_TEXT_BLOCKS", file_values, settings_values),
            default=20,
        ),
        screen_max_metadata_items=_parse_int(
            _get_value("ATLAS_SCREEN_MAX_METADATA_ITEMS", file_values, settings_values),
            default=50,
        ),
        uia_max_elements=_parse_int(
            _get_value("ATLAS_UIA_MAX_ELEMENTS", file_values, settings_values),
            default=50,
        ),
        ui_inspect_max_candidates=_parse_int(
            _get_value("ATLAS_UI_INSPECT_MAX_CANDIDATES", file_values, settings_values),
            default=5,
        ),
        desktop_shell_backend=(
            _get_value("ATLAS_DESKTOP_SHELL_BACKEND", file_values, settings_values) or "headless"
        ).casefold(),
        desktop_shell_fallback_to_headless=_parse_bool(
            _get_value("ATLAS_DESKTOP_SHELL_FALLBACK_TO_HEADLESS", file_values, settings_values),
            default=True,
        ),
        assistant_window_on_start=_parse_bool(
            _get_value("ATLAS_ASSISTANT_WINDOW_ON_START", file_values, settings_values),
            default=False,
        ),
    )

    if not config.openai_api_key:
        logger.warning("OPENAI_API_KEY is not set. Realtime adapter will stay in skeleton mode.")

    return config


def resolve_user_data_config_paths(
    config: AtlasConfig,
    *,
    base_dir: str | Path | None = None,
) -> AtlasConfig:
    """Return config with mutable runtime paths resolved to safe user-data paths.

    ``load_config`` preserves the historical raw values for tests and callers
    that only need configuration semantics.  Runtime/bootstrap code should use
    this helper before opening logs, settings, memory, audit or diagnostics.
    """
    from atlas.packaging.paths import resolve_user_data_path

    return replace(
        config,
        log_path=_resolve_optional_user_path(config.log_path, base_dir=base_dir),
        settings_path=str(resolve_user_data_path(config.settings_path, base_dir=base_dir)),
        audit_log_path=_resolve_optional_user_path(config.audit_log_path, base_dir=base_dir),
        memory_path=_resolve_special_user_path(config.memory_path, base_dir=base_dir),
        diagnostic_export_path=str(
            resolve_user_data_path(config.diagnostic_export_path, base_dir=base_dir)
        ),
        telemetry_path=str(resolve_user_data_path(config.telemetry_path, base_dir=base_dir)),
    )


def _resolve_model_settings(
    file_values: dict[str, str],
    settings_values: dict[str, str],
) -> tuple[str, str | None]:
    process_model = os.getenv("ATLAS_MODEL")
    if process_model is not None and process_model.strip():
        model = process_model.strip()
        return model, model_preset_for_model(model)

    raw_preset = _get_value("ATLAS_MODEL_PRESET", file_values, settings_values)
    if raw_preset:
        preset = normalize_model_preset(raw_preset)
        return model_for_preset(preset), preset

    raw_model = _get_value("ATLAS_MODEL", file_values, settings_values)
    if raw_model:
        model = raw_model.strip()
        return model, model_preset_for_model(model)

    return DEFAULT_MODEL, DEFAULT_MODEL_PRESET


def _get_value(
    key: str,
    file_values: dict[str, str],
    settings_values: dict[str, str] | None = None,
) -> str:
    env_value = os.getenv(key)
    if env_value is not None:
        return env_value.strip()
    if settings_values and key in settings_values:
        return settings_values[key].strip()
    return file_values.get(key, "").strip()


def _get_env_or_file_value(key: str, file_values: dict[str, str]) -> str:
    env_value = os.getenv(key)
    if env_value is not None:
        return env_value.strip()
    return file_values.get(key, "").strip()


def _resolve_settings_path(
    value: str,
    *,
    default_path: Path,
    env_path: Path | None,
) -> str:
    if not value:
        return str(default_path)

    path = Path(value).expanduser()
    if path.is_absolute() or env_path is None:
        return str(path)
    return str(env_path.parent / path)


def _resolve_optional_user_path(value: str | None, *, base_dir: str | Path | None) -> str | None:
    if not value:
        return None
    return _resolve_special_user_path(value, base_dir=base_dir)


def _resolve_special_user_path(value: str, *, base_dir: str | Path | None) -> str:
    if value == ":memory:":
        return value
    from atlas.packaging.paths import resolve_user_data_path

    return str(resolve_user_data_path(value, base_dir=base_dir))


def _read_dotenv(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}

    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().casefold() in {"1", "true", "yes", "y", "on"}


def _parse_float(value: str | None, default: float) -> float:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except ValueError:
        logger.warning("invalid_float_config_value", extra={"value": value, "default": default})
        return default


def _parse_int(value: str | None, default: int) -> int:
    if value is None or value == "":
        return default
    try:
        return int(value)
    except ValueError:
        logger.warning("invalid_int_config_value", extra={"value": value, "default": default})
        return default
