from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from atlas.app.control_plane import model_preset_id_for_value, normalize_voice_input_mode

logger = logging.getLogger(__name__)

SETTINGS_SCHEMA_VERSION = "atlas.settings.v1"
DEFAULT_SETTINGS_PATH = "atlas_settings.json"

SETTINGS_FIELD_ENV_KEYS: dict[str, str] = {
    "model": "ATLAS_MODEL",
    "model_preset": "ATLAS_MODEL_PRESET",
    "voice_input_mode": "ATLAS_VOICE_INPUT_MODE",
    "push_to_talk_hotkey": "ATLAS_PUSH_TO_TALK_HOTKEY",
    "push_to_talk_toggle": "ATLAS_PUSH_TO_TALK_TOGGLE",
    "wake_word": "ATLAS_WAKE_WORD",
    "wake_word_provider": "ATLAS_WAKE_WORD_PROVIDER",
    "wake_word_confidence_threshold": "ATLAS_WAKE_WORD_CONFIDENCE_THRESHOLD",
    "wake_word_cooldown_seconds": "ATLAS_WAKE_WORD_COOLDOWN_SECONDS",
    "wake_word_model_path": "ATLAS_WAKE_WORD_MODEL_PATH",
    "wake_word_inference_framework": "ATLAS_WAKE_WORD_INFERENCE_FRAMEWORK",
    "wake_word_allow_mock_fallback": "ATLAS_WAKE_WORD_ALLOW_MOCK_FALLBACK",
    "audio_sample_rate": "ATLAS_AUDIO_SAMPLE_RATE",
    "audio_channels": "ATLAS_AUDIO_CHANNELS",
    "audio_sample_width": "ATLAS_AUDIO_SAMPLE_WIDTH",
    "audio_frame_duration_ms": "ATLAS_AUDIO_FRAME_DURATION_MS",
    "audio_buffer_frames": "ATLAS_AUDIO_BUFFER_FRAMES",
    "audio_output_jitter_buffer_ms": "ATLAS_AUDIO_OUTPUT_JITTER_BUFFER_MS",
    "audio_input_device": "ATLAS_AUDIO_INPUT_DEVICE",
    "audio_output_device": "ATLAS_AUDIO_OUTPUT_DEVICE",
    "audio_fake_mode": "ATLAS_AUDIO_FAKE_MODE",
    "memory_enabled": "ATLAS_MEMORY_ENABLED",
    "memory_record_command_history": "ATLAS_MEMORY_RECORD_COMMAND_HISTORY",
    "memory_record_conversation_summaries": "ATLAS_MEMORY_RECORD_CONVERSATION_SUMMARIES",
    "confirm_high_risk": "ATLAS_CONFIRM_HIGH_RISK",
    "confirmation_timeout_seconds": "ATLAS_CONFIRMATION_TIMEOUT_SECONDS",
    "diagnostic_export_path": "ATLAS_DIAGNOSTIC_EXPORT_PATH",
    "diagnostic_max_files": "ATLAS_DIAGNOSTIC_MAX_FILES",
    "diagnostic_max_file_bytes": "ATLAS_DIAGNOSTIC_MAX_FILE_BYTES",
    "diagnostic_max_total_bytes": "ATLAS_DIAGNOSTIC_MAX_TOTAL_BYTES",
    "telemetry_enabled": "ATLAS_TELEMETRY_ENABLED",
    "telemetry_path": "ATLAS_TELEMETRY_PATH",
    "telemetry_max_events": "ATLAS_TELEMETRY_MAX_EVENTS",
    "telemetry_max_file_bytes": "ATLAS_TELEMETRY_MAX_FILE_BYTES",
    "screen_context_enabled": "ATLAS_SCREEN_CONTEXT_ENABLED",
    "screen_capture_provider": "ATLAS_SCREEN_CAPTURE_PROVIDER",
    "uia_enabled": "ATLAS_UIA_ENABLED",
    "ocr_provider": "ATLAS_OCR_PROVIDER",
    "screen_observe_interval_ms": "ATLAS_SCREEN_OBSERVE_INTERVAL_MS",
    "screen_max_frame_bytes": "ATLAS_SCREEN_MAX_FRAME_BYTES",
    "screen_max_text_blocks": "ATLAS_SCREEN_MAX_TEXT_BLOCKS",
    "screen_max_metadata_items": "ATLAS_SCREEN_MAX_METADATA_ITEMS",
    "uia_max_elements": "ATLAS_UIA_MAX_ELEMENTS",
    "ui_inspect_max_candidates": "ATLAS_UI_INSPECT_MAX_CANDIDATES",
    "desktop_shell_backend": "ATLAS_DESKTOP_SHELL_BACKEND",
    "desktop_shell_fallback_to_headless": "ATLAS_DESKTOP_SHELL_FALLBACK_TO_HEADLESS",
}
ENV_KEY_SETTINGS_FIELDS = {value: key for key, value in SETTINGS_FIELD_ENV_KEYS.items()}


def read_persistent_settings(path: str | Path | None) -> dict[str, str]:
    if not path:
        return {}

    document = read_settings_document(path)
    settings = document.get("settings") if isinstance(document.get("settings"), dict) else document
    values: dict[str, str] = {}
    for field_name, env_key in SETTINGS_FIELD_ENV_KEYS.items():
        if field_name in settings:
            string_value = _stringify_setting_value(settings[field_name])
        elif env_key in settings:
            string_value = _stringify_setting_value(settings[env_key])
        else:
            continue

        if string_value is not None:
            values[env_key] = string_value
    return values


def read_settings_document(path: str | Path) -> dict[str, Any]:
    settings_path = Path(path)
    if not settings_path.exists():
        return {"schema_version": SETTINGS_SCHEMA_VERSION, "settings": {}}

    try:
        raw_data = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning(
            "settings_file_ignored_invalid_json",
            extra={"path": str(settings_path), "error": str(exc)},
        )
        return {"schema_version": SETTINGS_SCHEMA_VERSION, "settings": {}}

    if not isinstance(raw_data, dict):
        logger.warning("settings_file_ignored_non_object", extra={"path": str(settings_path)})
        return {"schema_version": SETTINGS_SCHEMA_VERSION, "settings": {}}

    if "settings" in raw_data and not isinstance(raw_data.get("settings"), dict):
        logger.warning("settings_file_ignored_invalid_settings", extra={"path": str(settings_path)})
        return {"schema_version": SETTINGS_SCHEMA_VERSION, "settings": {}}
    return raw_data


def write_persistent_settings(
    path: str | Path,
    values: dict[str, Any],
) -> dict[str, Any]:
    settings_path = Path(path)
    existing_document = read_settings_document(settings_path)
    existing_settings = existing_document.get("settings")
    if not isinstance(existing_settings, dict):
        existing_settings = {}

    updated_settings = dict(existing_settings)
    for raw_key, raw_value in values.items():
        field_name = _normalize_setting_field(str(raw_key))
        if field_name is None:
            logger.warning("settings_field_ignored_not_allowed", extra={"field": str(raw_key)})
            continue

        string_value = _stringify_setting_value(raw_value)
        if string_value is None:
            updated_settings.pop(field_name, None)
            continue
        updated_settings[field_name] = _json_value_for_setting(field_name, string_value)

    document = {
        "schema_version": SETTINGS_SCHEMA_VERSION,
        "settings": updated_settings,
    }
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(
        json.dumps(document, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return document


def _normalize_setting_field(key: str) -> str | None:
    normalized = key.strip()
    if normalized in SETTINGS_FIELD_ENV_KEYS:
        return normalized
    return ENV_KEY_SETTINGS_FIELDS.get(normalized)


def _stringify_setting_value(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    if isinstance(value, str):
        return value.strip()
    logger.warning("settings_value_ignored_unsupported_type", extra={"type": type(value).__name__})
    return None


def _json_value_for_setting(field_name: str, value: str) -> Any:
    if field_name == "model_preset":
        return model_preset_id_for_value(value) or value
    if field_name == "voice_input_mode":
        return normalize_voice_input_mode(value)
    if field_name in {
        "audio_fake_mode",
        "push_to_talk_toggle",
        "wake_word_allow_mock_fallback",
        "memory_enabled",
        "memory_record_command_history",
        "memory_record_conversation_summaries",
        "confirm_high_risk",
        "telemetry_enabled",
        "screen_context_enabled",
        "uia_enabled",
        "desktop_shell_fallback_to_headless",
    }:
        return value.casefold() in {"1", "true", "yes", "y", "on"}
    if field_name in {
        "wake_word_confidence_threshold",
        "wake_word_cooldown_seconds",
        "confirmation_timeout_seconds",
    }:
        try:
            return float(value)
        except ValueError:
            return value
    if field_name in {
        "audio_sample_rate",
        "audio_channels",
        "audio_sample_width",
        "audio_frame_duration_ms",
        "audio_buffer_frames",
        "audio_output_jitter_buffer_ms",
        "diagnostic_max_files",
        "diagnostic_max_file_bytes",
        "diagnostic_max_total_bytes",
        "telemetry_max_events",
        "telemetry_max_file_bytes",
        "screen_observe_interval_ms",
        "screen_max_frame_bytes",
        "screen_max_text_blocks",
        "screen_max_metadata_items",
        "uia_max_elements",
        "ui_inspect_max_candidates",
    }:
        try:
            return int(value)
        except ValueError:
            return value
    return value
