from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelPresetSpec:
    preset_id: str
    label: str
    model: str


DEFAULT_MODEL_PRESET = "gpt_mini"
MODEL_PRESETS: dict[str, ModelPresetSpec] = {
    "gpt_1_5": ModelPresetSpec(
        preset_id="gpt_1_5",
        label="GPT 1.5",
        model="gpt-realtime-1.5",
    ),
    "gpt_mini": ModelPresetSpec(
        preset_id="gpt_mini",
        label="GPT Mini",
        model="gpt-realtime-mini",
    ),
}
MODEL_PRESET_OPTIONS: tuple[tuple[str, str], ...] = tuple(
    (preset.preset_id, preset.label) for preset in MODEL_PRESETS.values()
)
DEFAULT_MODEL = MODEL_PRESETS[DEFAULT_MODEL_PRESET].model

DEFAULT_VOICE_INPUT_MODE = "wake_word"
VOICE_INPUT_MODES: tuple[str, ...] = (
    "wake_word",
    "push_to_talk_hold",
    "push_to_talk_toggle",
    "manual",
)
VOICE_INPUT_MODE_LABELS: dict[str, str] = {
    "wake_word": "Wake word",
    "push_to_talk_hold": "Push to talk hold",
    "push_to_talk_toggle": "Push to talk toggle",
    "manual": "Manual",
}
VOICE_INPUT_MODE_OPTIONS: tuple[tuple[str, str], ...] = tuple(
    (mode, VOICE_INPUT_MODE_LABELS[mode]) for mode in VOICE_INPUT_MODES
)
DEFAULT_PUSH_TO_TALK_HOTKEY = "ctrl+space"


def model_preset_id_for_value(value: object) -> str | None:
    if value is None:
        return None
    normalized = _normalize_identifier(str(value))
    aliases = {
        "gpt_15": "gpt_1_5",
        "gpt_1_5": "gpt_1_5",
        "gpt_realtime_15": "gpt_1_5",
        "gpt_realtime_1_5": "gpt_1_5",
        "gpt_mini": "gpt_mini",
        "mini": "gpt_mini",
        "gpt_realtime_mini": "gpt_mini",
    }
    if normalized in aliases:
        return aliases[normalized]

    lowered = str(value).strip().casefold()
    for preset in MODEL_PRESETS.values():
        if lowered in {
            preset.preset_id.casefold(),
            preset.label.casefold(),
            preset.model.casefold(),
        }:
            return preset.preset_id
    return None


def normalize_model_preset(
    value: object,
    *,
    default: str | None = DEFAULT_MODEL_PRESET,
) -> str | None:
    return model_preset_id_for_value(value) or default


def model_for_preset(value: object, *, default: str = DEFAULT_MODEL_PRESET) -> str:
    preset_id = normalize_model_preset(value, default=default) or default
    return MODEL_PRESETS[preset_id].model


def model_preset_for_model(model: str | None) -> str | None:
    if not model:
        return None
    normalized = model.strip().casefold()
    for preset in MODEL_PRESETS.values():
        if preset.model.casefold() == normalized:
            return preset.preset_id
    return None


def model_label_for_preset(value: object) -> str:
    preset_id = normalize_model_preset(value)
    if preset_id and preset_id in MODEL_PRESETS:
        return MODEL_PRESETS[preset_id].label
    return "Custom model"


def model_label_for_model(model: str | None) -> str:
    preset_id = model_preset_for_model(model)
    return model_label_for_preset(preset_id) if preset_id else "Custom model"


def normalize_voice_input_mode(
    value: object,
    *,
    default: str = DEFAULT_VOICE_INPUT_MODE,
) -> str:
    if value is None:
        return default
    normalized = _normalize_identifier(str(value))
    aliases = {
        "wake": "wake_word",
        "wakeword": "wake_word",
        "wake_word": "wake_word",
        "ptt": "push_to_talk_hold",
        "ptt_hold": "push_to_talk_hold",
        "hold": "push_to_talk_hold",
        "push_to_talk_hold": "push_to_talk_hold",
        "ptt_toggle": "push_to_talk_toggle",
        "toggle": "push_to_talk_toggle",
        "push_to_talk_toggle": "push_to_talk_toggle",
        "manual": "manual",
    }
    return aliases.get(normalized, default)


def voice_input_mode_label(value: object) -> str:
    mode = normalize_voice_input_mode(value)
    return VOICE_INPUT_MODE_LABELS[mode]


def _normalize_identifier(value: str) -> str:
    return (
        value.strip()
        .casefold()
        .replace("-", "_")
        .replace(".", "_")
        .replace(" ", "_")
    )
