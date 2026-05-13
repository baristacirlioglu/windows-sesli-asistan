from __future__ import annotations

import html
from dataclasses import dataclass, field
from typing import Any

from atlas.app.config import AtlasConfig
from atlas.app.control_plane import (
    DEFAULT_MODEL_PRESET,
    MODEL_PRESET_OPTIONS,
    VOICE_INPUT_MODE_OPTIONS,
    model_for_preset,
    model_label_for_preset,
    model_preset_for_model,
    model_preset_id_for_value,
    normalize_voice_input_mode,
    voice_input_mode_label,
)
from atlas.app.settings import SETTINGS_FIELD_ENV_KEYS, write_persistent_settings
from atlas.audio.devices import (
    AudioDeviceCatalog,
    AudioDeviceEnumerator,
    AudioDeviceViewModel,
    HeadlessAudioDeviceEnumerator,
)

ALLOWED_WAKE_WORD_PROVIDERS = ("mock", "openwakeword", "vosk", "windows_speech")
ALLOWED_DESKTOP_SHELL_BACKENDS = ("headless", "pystray_pywebview")
ALLOWED_SCREEN_CAPTURE_PROVIDERS = ("fake",)
ALLOWED_OCR_PROVIDERS = ("fake",)


class SettingsValidationError(ValueError):
    pass


@dataclass(frozen=True)
class SettingsViewModel:
    model: str
    model_preset: str
    model_label: str
    voice_input_mode: str
    voice_input_mode_label: str
    push_to_talk_hotkey: str
    push_to_talk_toggle: bool
    wake_word: str
    wake_word_provider: str
    wake_word_confidence_threshold: float
    wake_word_cooldown_seconds: float
    wake_word_model_path: str | None
    wake_word_inference_framework: str
    wake_word_allow_mock_fallback: bool
    audio_sample_rate: int
    audio_channels: int
    audio_sample_width: int
    audio_frame_duration_ms: int
    audio_buffer_frames: int
    audio_output_jitter_buffer_ms: int
    audio_input_device: str | None
    audio_output_device: str | None
    audio_fake_mode: bool
    memory_enabled: bool
    memory_record_command_history: bool
    memory_record_conversation_summaries: bool
    confirm_high_risk: bool
    confirmation_timeout_seconds: float
    diagnostic_export_path: str
    diagnostic_max_files: int
    diagnostic_max_file_bytes: int
    diagnostic_max_total_bytes: int
    telemetry_enabled: bool
    telemetry_path: str
    telemetry_max_events: int
    telemetry_max_file_bytes: int
    screen_context_enabled: bool
    screen_capture_provider: str
    uia_enabled: bool
    ocr_provider: str
    screen_observe_interval_ms: int
    screen_max_frame_bytes: int
    screen_max_text_blocks: int
    screen_max_metadata_items: int
    uia_max_elements: int
    ui_inspect_max_candidates: int
    desktop_shell_backend: str
    desktop_shell_fallback_to_headless: bool
    settings_path: str
    available_model_presets: tuple[tuple[str, str], ...] = MODEL_PRESET_OPTIONS
    available_voice_input_modes: tuple[tuple[str, str], ...] = VOICE_INPUT_MODE_OPTIONS
    available_wake_word_providers: tuple[str, ...] = ALLOWED_WAKE_WORD_PROVIDERS
    available_screen_capture_providers: tuple[str, ...] = ALLOWED_SCREEN_CAPTURE_PROVIDERS
    available_ocr_providers: tuple[str, ...] = ALLOWED_OCR_PROVIDERS
    audio_input_devices: tuple[AudioDeviceViewModel, ...] = field(default_factory=tuple)
    audio_output_devices: tuple[AudioDeviceViewModel, ...] = field(default_factory=tuple)
    audio_device_error: str | None = None


@dataclass(frozen=True)
class SettingsShellControl:
    control_id: str
    label: str
    control_type: str
    value: Any
    options: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    enabled: bool = True
    help_text: str = ""


@dataclass(frozen=True)
class SettingsShellTab:
    tab_id: str
    label: str
    controls: tuple[SettingsShellControl, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class SettingsShellLayout:
    tabs: tuple[SettingsShellTab, ...]
    active_tab_id: str = "general"


@dataclass(frozen=True)
class SettingsSaveResult:
    success: bool
    view: SettingsViewModel
    saved_fields: dict[str, Any] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


class HeadlessSettingsUI:
    def __init__(self) -> None:
        self.latest_view: SettingsViewModel | None = None
        self.saved_events: list[dict[str, Any]] = []
        self.validation_errors: list[dict[str, str]] = []

    def show_settings(self, view: SettingsViewModel) -> None:
        self.latest_view = view

    def mark_saved(self, fields: dict[str, Any]) -> None:
        self.saved_events.append(dict(fields))

    def show_validation_errors(self, errors: dict[str, str]) -> None:
        self.validation_errors.append(dict(errors))


class SettingsController:
    def __init__(
        self,
        config: AtlasConfig,
        *,
        ui: HeadlessSettingsUI | None = None,
        settings_path: str | None = None,
        device_enumerator: AudioDeviceEnumerator | None = None,
    ) -> None:
        self.config = config
        self.ui = ui or HeadlessSettingsUI()
        self.settings_path = settings_path or config.settings_path
        self.device_enumerator = device_enumerator or HeadlessAudioDeviceEnumerator()

    def load_view(self) -> SettingsViewModel:
        view = settings_view_from_config(
            self.config,
            settings_path=self.settings_path,
            device_catalog=self._list_audio_devices(),
        )
        self.ui.show_settings(view)
        return view

    def save(self, updates: dict[str, Any]) -> SettingsSaveResult:
        current_view = self.load_view()
        try:
            normalized_updates = validate_settings_updates(updates)
        except SettingsValidationError as exc:
            errors = {str(exc).split(":", 1)[0]: str(exc)}
            self.ui.show_validation_errors(errors)
            return SettingsSaveResult(success=False, view=current_view, errors=errors)

        document = write_persistent_settings(self.settings_path, normalized_updates)
        saved_settings = document.get("settings")
        if not isinstance(saved_settings, dict):
            saved_settings = normalized_updates
        updated_view = settings_view_from_values(
            current_view,
            {field: saved_settings.get(field) for field in SETTINGS_FIELD_ENV_KEYS},
        )
        self.ui.show_settings(updated_view)
        self.ui.mark_saved(normalized_updates)
        return SettingsSaveResult(
            success=True,
            view=updated_view,
            saved_fields=normalized_updates,
        )

    def _list_audio_devices(self) -> AudioDeviceCatalog:
        return _list_audio_devices_for(self.device_enumerator)


def settings_view_from_config(
    config: AtlasConfig,
    *,
    settings_path: str | None = None,
    device_catalog: AudioDeviceCatalog | None = None,
) -> SettingsViewModel:
    catalog = device_catalog or AudioDeviceCatalog()
    return SettingsViewModel(
        model=config.model,
        model_preset=(
            config.model_preset or model_preset_for_model(config.model) or DEFAULT_MODEL_PRESET
        ),
        model_label=model_label_for_preset(
            config.model_preset or model_preset_for_model(config.model) or DEFAULT_MODEL_PRESET
        ),
        voice_input_mode=normalize_voice_input_mode(config.voice_input_mode),
        voice_input_mode_label=voice_input_mode_label(config.voice_input_mode),
        push_to_talk_hotkey=config.push_to_talk_hotkey,
        push_to_talk_toggle=config.push_to_talk_toggle,
        wake_word=config.wake_word,
        wake_word_provider=config.wake_word_provider,
        wake_word_confidence_threshold=config.wake_word_confidence_threshold,
        wake_word_cooldown_seconds=config.wake_word_cooldown_seconds,
        wake_word_model_path=config.wake_word_model_path,
        wake_word_inference_framework=config.wake_word_inference_framework,
        wake_word_allow_mock_fallback=config.wake_word_allow_mock_fallback,
        audio_sample_rate=config.audio_sample_rate,
        audio_channels=config.audio_channels,
        audio_sample_width=config.audio_sample_width,
        audio_frame_duration_ms=config.audio_frame_duration_ms,
        audio_buffer_frames=config.audio_buffer_frames,
        audio_output_jitter_buffer_ms=config.audio_output_jitter_buffer_ms,
        audio_input_device=config.audio_input_device,
        audio_output_device=config.audio_output_device,
        audio_fake_mode=config.audio_fake_mode,
        memory_enabled=config.memory_enabled,
        memory_record_command_history=config.memory_record_command_history,
        memory_record_conversation_summaries=config.memory_record_conversation_summaries,
        confirm_high_risk=config.confirm_high_risk,
        confirmation_timeout_seconds=config.confirmation_timeout_seconds,
        diagnostic_export_path=config.diagnostic_export_path,
        diagnostic_max_files=config.diagnostic_max_files,
        diagnostic_max_file_bytes=config.diagnostic_max_file_bytes,
        diagnostic_max_total_bytes=config.diagnostic_max_total_bytes,
        telemetry_enabled=config.telemetry_enabled,
        telemetry_path=config.telemetry_path,
        telemetry_max_events=config.telemetry_max_events,
        telemetry_max_file_bytes=config.telemetry_max_file_bytes,
        screen_context_enabled=config.screen_context_enabled,
        screen_capture_provider=config.screen_capture_provider,
        uia_enabled=config.uia_enabled,
        ocr_provider=config.ocr_provider,
        screen_observe_interval_ms=config.screen_observe_interval_ms,
        screen_max_frame_bytes=config.screen_max_frame_bytes,
        screen_max_text_blocks=config.screen_max_text_blocks,
        screen_max_metadata_items=config.screen_max_metadata_items,
        uia_max_elements=config.uia_max_elements,
        ui_inspect_max_candidates=config.ui_inspect_max_candidates,
        desktop_shell_backend=config.desktop_shell_backend,
        desktop_shell_fallback_to_headless=config.desktop_shell_fallback_to_headless,
        settings_path=settings_path or config.settings_path,
        audio_input_devices=catalog.input_devices,
        audio_output_devices=catalog.output_devices,
        audio_device_error=catalog.error,
    )


def settings_view_from_values(
    view: SettingsViewModel,
    values: dict[str, Any],
) -> SettingsViewModel:
    merged = {
        "model": view.model,
        "model_preset": view.model_preset,
        "model_label": view.model_label,
        "voice_input_mode": view.voice_input_mode,
        "voice_input_mode_label": view.voice_input_mode_label,
        "push_to_talk_hotkey": view.push_to_talk_hotkey,
        "push_to_talk_toggle": view.push_to_talk_toggle,
        "wake_word": view.wake_word,
        "wake_word_provider": view.wake_word_provider,
        "wake_word_confidence_threshold": view.wake_word_confidence_threshold,
        "wake_word_cooldown_seconds": view.wake_word_cooldown_seconds,
        "wake_word_model_path": view.wake_word_model_path,
        "wake_word_inference_framework": view.wake_word_inference_framework,
        "wake_word_allow_mock_fallback": view.wake_word_allow_mock_fallback,
        "audio_sample_rate": view.audio_sample_rate,
        "audio_channels": view.audio_channels,
        "audio_sample_width": view.audio_sample_width,
        "audio_frame_duration_ms": view.audio_frame_duration_ms,
        "audio_buffer_frames": view.audio_buffer_frames,
        "audio_output_jitter_buffer_ms": view.audio_output_jitter_buffer_ms,
        "audio_input_device": view.audio_input_device,
        "audio_output_device": view.audio_output_device,
        "audio_fake_mode": view.audio_fake_mode,
        "memory_enabled": view.memory_enabled,
        "memory_record_command_history": view.memory_record_command_history,
        "memory_record_conversation_summaries": view.memory_record_conversation_summaries,
        "confirm_high_risk": view.confirm_high_risk,
        "confirmation_timeout_seconds": view.confirmation_timeout_seconds,
        "diagnostic_export_path": view.diagnostic_export_path,
        "diagnostic_max_files": view.diagnostic_max_files,
        "diagnostic_max_file_bytes": view.diagnostic_max_file_bytes,
        "diagnostic_max_total_bytes": view.diagnostic_max_total_bytes,
        "telemetry_enabled": view.telemetry_enabled,
        "telemetry_path": view.telemetry_path,
        "telemetry_max_events": view.telemetry_max_events,
        "telemetry_max_file_bytes": view.telemetry_max_file_bytes,
        "screen_context_enabled": view.screen_context_enabled,
        "screen_capture_provider": view.screen_capture_provider,
        "uia_enabled": view.uia_enabled,
        "ocr_provider": view.ocr_provider,
        "screen_observe_interval_ms": view.screen_observe_interval_ms,
        "screen_max_frame_bytes": view.screen_max_frame_bytes,
        "screen_max_text_blocks": view.screen_max_text_blocks,
        "screen_max_metadata_items": view.screen_max_metadata_items,
        "uia_max_elements": view.uia_max_elements,
        "ui_inspect_max_candidates": view.ui_inspect_max_candidates,
        "desktop_shell_backend": view.desktop_shell_backend,
        "desktop_shell_fallback_to_headless": view.desktop_shell_fallback_to_headless,
        "settings_path": view.settings_path,
        "available_model_presets": view.available_model_presets,
        "available_voice_input_modes": view.available_voice_input_modes,
        "available_wake_word_providers": view.available_wake_word_providers,
        "available_screen_capture_providers": view.available_screen_capture_providers,
        "available_ocr_providers": view.available_ocr_providers,
        "audio_input_devices": view.audio_input_devices,
        "audio_output_devices": view.audio_output_devices,
        "audio_device_error": view.audio_device_error,
    }
    for key, value in values.items():
        if value is None:
            continue
        if key == "model_preset":
            preset = model_preset_id_for_value(value)
            if preset:
                merged["model_preset"] = preset
                merged["model_label"] = model_label_for_preset(preset)
                merged["model"] = model_for_preset(preset)
            continue
        if key == "model":
            model = str(value)
            preset = model_preset_for_model(model)
            merged["model"] = model
            if preset:
                merged["model_preset"] = preset
                merged["model_label"] = model_label_for_preset(preset)
            continue
        if key == "voice_input_mode":
            mode = normalize_voice_input_mode(value)
            merged["voice_input_mode"] = mode
            merged["voice_input_mode_label"] = voice_input_mode_label(mode)
            continue
        merged[key] = value
    return SettingsViewModel(**merged)


def build_settings_shell_layout(view: SettingsViewModel) -> SettingsShellLayout:
    return SettingsShellLayout(
        tabs=(
            SettingsShellTab(
                tab_id="general",
                label="General",
                controls=(
                    SettingsShellControl(
                        "model_preset",
                        "Model",
                        "select",
                        view.model_preset,
                        options=view.available_model_presets,
                    ),
                    SettingsShellControl(
                        "voice_input_mode",
                        "Voice mode",
                        "select",
                        view.voice_input_mode,
                        options=view.available_voice_input_modes,
                    ),
                    SettingsShellControl(
                        "push_to_talk_hotkey",
                        "Push-to-talk hotkey",
                        "text",
                        view.push_to_talk_hotkey,
                    ),
                    SettingsShellControl(
                        "push_to_talk_toggle",
                        "Push-to-talk toggle",
                        "checkbox",
                        view.push_to_talk_toggle,
                    ),
                    SettingsShellControl(
                        "wake_word",
                        "Wake phrase",
                        "text",
                        view.wake_word,
                    ),
                    SettingsShellControl(
                        "wake_word_provider",
                        "Wake provider",
                        "select",
                        view.wake_word_provider,
                        options=tuple(
                            (provider, provider) for provider in view.available_wake_word_providers
                        ),
                    ),
                    SettingsShellControl(
                        "wake_word_model_path",
                        "Wake model path",
                        "text",
                        view.wake_word_model_path or "",
                    ),
                    SettingsShellControl(
                        "wake_word_inference_framework",
                        "Wake inference",
                        "select",
                        view.wake_word_inference_framework,
                        options=(("onnx", "onnx"), ("tflite", "tflite")),
                    ),
                    SettingsShellControl(
                        "wake_word_allow_mock_fallback",
                        "Mock fallback",
                        "checkbox",
                        view.wake_word_allow_mock_fallback,
                    ),
                    SettingsShellControl(
                        "audio_fake_mode",
                        "Fake audio mode",
                        "checkbox",
                        view.audio_fake_mode,
                    ),
                    SettingsShellControl(
                        "desktop_shell_backend",
                        "Shell backend",
                        "select",
                        view.desktop_shell_backend,
                        options=tuple(
                            (backend, backend) for backend in ALLOWED_DESKTOP_SHELL_BACKENDS
                        ),
                    ),
                    SettingsShellControl(
                        "desktop_shell_fallback_to_headless",
                        "Fallback to headless shell",
                        "checkbox",
                        view.desktop_shell_fallback_to_headless,
                    ),
                ),
            ),
            SettingsShellTab(
                tab_id="devices",
                label="Devices",
                controls=(
                    SettingsShellControl(
                        "audio_input_device",
                        "Input device",
                        "select",
                        view.audio_input_device or "",
                        options=_device_options(view.audio_input_devices),
                    ),
                    SettingsShellControl(
                        "audio_output_device",
                        "Output device",
                        "select",
                        view.audio_output_device or "",
                        options=_device_options(view.audio_output_devices),
                    ),
                    SettingsShellControl(
                        "audio_sample_rate",
                        "Sample rate",
                        "number",
                        view.audio_sample_rate,
                    ),
                    SettingsShellControl(
                        "audio_channels",
                        "Channels",
                        "number",
                        view.audio_channels,
                    ),
                    SettingsShellControl(
                        "audio_sample_width",
                        "Sample width bytes",
                        "number",
                        view.audio_sample_width,
                    ),
                    SettingsShellControl(
                        "audio_frame_duration_ms",
                        "Frame duration ms",
                        "number",
                        view.audio_frame_duration_ms,
                    ),
                    SettingsShellControl(
                        "audio_buffer_frames",
                        "Input buffer frames",
                        "number",
                        view.audio_buffer_frames,
                    ),
                    SettingsShellControl(
                        "audio_output_jitter_buffer_ms",
                        "Speaker jitter ms",
                        "number",
                        view.audio_output_jitter_buffer_ms,
                    ),
                ),
            ),
            SettingsShellTab(
                tab_id="memory_privacy",
                label="Memory Privacy",
                controls=(
                    SettingsShellControl(
                        "memory_enabled",
                        "Memory enabled",
                        "checkbox",
                        view.memory_enabled,
                    ),
                    SettingsShellControl(
                        "memory_record_command_history",
                        "Command history",
                        "checkbox",
                        view.memory_record_command_history,
                        enabled=view.memory_enabled,
                        help_text="Disabled when memory is off.",
                    ),
                    SettingsShellControl(
                        "memory_record_conversation_summaries",
                        "Conversation summaries",
                        "checkbox",
                        view.memory_record_conversation_summaries,
                        enabled=view.memory_enabled,
                        help_text="Disabled when memory is off.",
                    ),
                ),
            ),
            SettingsShellTab(
                tab_id="screen_context",
                label="Screen Context",
                controls=(
                    SettingsShellControl(
                        "screen_context_enabled",
                        "Screen context enabled",
                        "checkbox",
                        view.screen_context_enabled,
                    ),
                    SettingsShellControl(
                        "screen_capture_provider",
                        "Capture provider",
                        "select",
                        view.screen_capture_provider,
                        options=tuple(
                            (provider, provider)
                            for provider in view.available_screen_capture_providers
                        ),
                        help_text="Fake provider only in Phase 23.",
                    ),
                    SettingsShellControl(
                        "uia_enabled",
                        "UIA enabled",
                        "checkbox",
                        view.uia_enabled,
                        help_text="Fake accessibility provider only in Phase 24.",
                    ),
                    SettingsShellControl(
                        "ocr_provider",
                        "OCR provider",
                        "select",
                        view.ocr_provider,
                        options=tuple(
                            (provider, provider) for provider in view.available_ocr_providers
                        ),
                        help_text="Fake OCR/text provider only in Phase 24.",
                    ),
                    SettingsShellControl(
                        "screen_observe_interval_ms",
                        "Observe interval ms",
                        "number",
                        view.screen_observe_interval_ms,
                        help_text="100 to 60000 ms.",
                    ),
                    SettingsShellControl(
                        "screen_max_frame_bytes",
                        "Max frame bytes",
                        "number",
                        view.screen_max_frame_bytes,
                        help_text="0 to 10485760 bytes. No full screenshots are persisted.",
                    ),
                    SettingsShellControl(
                        "screen_max_text_blocks",
                        "Max text blocks",
                        "number",
                        view.screen_max_text_blocks,
                        help_text="0 to 200 masked text previews.",
                    ),
                    SettingsShellControl(
                        "screen_max_metadata_items",
                        "Max metadata items",
                        "number",
                        view.screen_max_metadata_items,
                        help_text="1 to 1000 metadata items.",
                    ),
                    SettingsShellControl(
                        "uia_max_elements",
                        "Max UIA elements",
                        "number",
                        view.uia_max_elements,
                        help_text="0 to 200 fake accessibility elements.",
                    ),
                    SettingsShellControl(
                        "ui_inspect_max_candidates",
                        "Max inspect candidates",
                        "number",
                        view.ui_inspect_max_candidates,
                        help_text="1 to 20 candidate targets.",
                    ),
                ),
            ),
            SettingsShellTab(
                tab_id="diagnostics",
                label="Diagnostics",
                controls=(
                    SettingsShellControl(
                        "diagnostic_export_path",
                        "Export folder",
                        "text",
                        view.diagnostic_export_path,
                    ),
                    SettingsShellControl(
                        "diagnostic_max_files",
                        "Max log files",
                        "number",
                        view.diagnostic_max_files,
                        help_text="1 to 100 files.",
                    ),
                    SettingsShellControl(
                        "diagnostic_max_file_bytes",
                        "Per-file byte limit",
                        "number",
                        view.diagnostic_max_file_bytes,
                        help_text="1024 to 10485760 bytes.",
                    ),
                    SettingsShellControl(
                        "diagnostic_max_total_bytes",
                        "Total byte limit",
                        "number",
                        view.diagnostic_max_total_bytes,
                        help_text="1024 to 10485760 bytes.",
                    ),
                    SettingsShellControl(
                        "telemetry_enabled",
                        "Local metrics enabled",
                        "checkbox",
                        view.telemetry_enabled,
                    ),
                    SettingsShellControl(
                        "telemetry_path",
                        "Metrics file",
                        "text",
                        view.telemetry_path,
                    ),
                    SettingsShellControl(
                        "telemetry_max_events",
                        "Max metric events",
                        "number",
                        view.telemetry_max_events,
                        help_text="1 to 100000 local events.",
                    ),
                    SettingsShellControl(
                        "telemetry_max_file_bytes",
                        "Metrics byte limit",
                        "number",
                        view.telemetry_max_file_bytes,
                        help_text="1024 to 10485760 bytes.",
                    ),
                ),
            ),
        )
    )


def render_settings_shell_html(view: SettingsViewModel) -> str:
    layout = build_settings_shell_layout(view)
    nav = "\n".join(
        f'<button type="button" data-tab="{_escape(tab.tab_id)}">{_escape(tab.label)}</button>'
        for tab in layout.tabs
    )
    sections = "\n".join(_render_tab(tab) for tab in layout.tabs)
    audio_error = (
        f'<p class="error">{_escape(view.audio_device_error)}</p>'
        if view.audio_device_error
        else ""
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Atlas Settings</title>
  <style>
    body {{ margin: 0; font-family: Segoe UI, Arial, sans-serif; color: #202124; }}
    header {{ padding: 16px 20px; border-bottom: 1px solid #d8dde6; }}
    nav {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      padding: 12px 20px;
      border-bottom: 1px solid #d8dde6;
    }}
    button {{
      border: 1px solid #b8c1cc;
      background: #f8fafc;
      padding: 7px 10px;
      border-radius: 6px;
    }}
    button.primary {{ background: #111827; border-color: #111827; color: #ffffff; }}
    button.danger {{ background: #fff1f2; border-color: #fecdd3; color: #9f1239; }}
    button.secondary {{ background: #ffffff; }}
    main {{ padding: 8px 20px 24px; }}
    section {{ margin: 18px 0 22px; }}
    .field {{
      display: grid;
      grid-template-columns: minmax(180px, 240px) minmax(240px, 1fr);
      gap: 12px;
      align-items: center;
      margin: 10px 0;
    }}
    input, select {{
      min-height: 32px;
      border: 1px solid #b8c1cc;
      border-radius: 6px;
      padding: 4px 8px;
    }}
    input[type="checkbox"] {{ width: 18px; min-height: 18px; }}
    .actions {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }}
    .memory-actions {{ align-items: center; border-top: 1px solid #e5e7eb; padding-top: 12px; }}
    .field-help {{ color: #6b7280; font-size: 13px; margin-top: 3px; }}
    .result-panel {{
      border: 1px solid #d8dde6;
      border-radius: 6px;
      margin-top: 14px;
      padding: 10px 12px;
      min-height: 20px;
      background: #f8fafc;
    }}
    .result-panel.success {{ background: #ecfdf5; border-color: #bbf7d0; }}
    .result-panel.error {{ background: #fff1f2; border-color: #fecdd3; }}
    .result-panel.pending {{ background: #fff7ed; border-color: #fed7aa; }}
    .result-detail {{ color: #4b5563; font-size: 13px; margin-top: 4px; overflow-wrap: anywhere; }}
    .error {{ color: #9f1239; }}
  </style>
</head>
<body>
  <header><h1>Atlas Settings</h1></header>
  <nav aria-label="Settings tabs">{nav}</nav>
  <main>
    {audio_error}
    <form id="settings-form">
      {sections}
      <div class="actions">
        <button type="submit" class="primary">Save</button>
      </div>
      <output id="settings-result" class="result-panel" aria-live="polite">
        No changes saved.
      </output>
      <div id="settings-result-detail" class="result-detail"></div>
    </form>
  </main>
  <script>
    const form = document.getElementById("settings-form");
    const result = document.getElementById("settings-result");
    const resultDetail = document.getElementById("settings-result-detail");

    function readSettingsForm() {{
      const payload = {{}};
      form.querySelectorAll("input[name], select[name]").forEach((field) => {{
        if (field.disabled) return;
        payload[field.name] = field.type === "checkbox" ? field.checked : field.value;
      }});
      return payload;
    }}

    async function callAtlasApi(method, ...args) {{
      if (!window.pywebview || !window.pywebview.api || !window.pywebview.api[method]) {{
        return {{ success: false, error: "desktop api unavailable" }};
      }}
      return await window.pywebview.api[method](...args);
    }}

    function setResult(kind, message, detail) {{
      result.className = "result-panel " + kind;
      result.value = message;
      result.textContent = message;
      resultDetail.textContent = detail || "";
    }}

    function formatErrors(response) {{
      if (response && response.errors) {{
        return Object.keys(response.errors)
          .map((key) => key + ": " + response.errors[key])
          .join("; ");
      }}
      return response && response.error ? response.error : "";
    }}

    form.addEventListener("submit", async (event) => {{
      event.preventDefault();
      setResult("", "Saving...", "");
      const response = await callAtlasApi("save_settings", readSettingsForm());
      if (response && response.success) {{
        const saved = response.saved_fields ? Object.keys(response.saved_fields) : [];
        setResult(
          "success",
          response.message || "Settings saved.",
          saved.length ? "Saved fields: " + saved.join(", ") : "No changed fields returned."
        );
      }} else {{
        setResult(
          "error",
          response && response.message ? response.message : "Settings were not saved.",
          formatErrors(response)
        );
      }}
    }});

    document.querySelectorAll("[data-memory-action]").forEach((button) => {{
      button.addEventListener("click", async () => {{
        const action = button.getAttribute("data-memory-action");
        setResult("", "Memory action requested: " + action, "");
        const response = await callAtlasApi("memory_action", action, {{ limit: 20 }});
        if (response && response.message) {{
          setResult(response.success ? "success" : "error", response.message, response.error || "");
        }} else {{
          const ok = response && response.success;
          setResult(ok ? "success" : "error", ok ? "Done" : "Requested", "");
        }}
      }});
    }});
  </script>
</body>
</html>
"""


def _device_options(devices: tuple[AudioDeviceViewModel, ...]) -> tuple[tuple[str, str], ...]:
    options = [("", "System default")]
    for device in devices:
        label = device.name
        if device.host_api:
            label = f"{label} ({device.host_api})"
        if device.is_default and device.device_id:
            label = f"{label} - default"
        options.append((device.device_id, label))
    return tuple(options)


def _render_tab(tab: SettingsShellTab) -> str:
    controls = "\n".join(_render_control(control) for control in tab.controls)
    actions = _render_tab_actions(tab.tab_id)
    return (
        f'<section data-tab-panel="{_escape(tab.tab_id)}">'
        f"<h2>{_escape(tab.label)}</h2>{controls}{actions}</section>"
    )


def _render_tab_actions(tab_id: str) -> str:
    if tab_id != "memory_privacy":
        return ""
    return (
        '<div class="actions memory-actions" aria-label="Memory privacy actions">'
        '<button type="button" class="secondary" data-memory-action="view">View Snapshot</button>'
        '<button type="button" data-memory-action="disable">Disable Memory</button>'
        '<button type="button" class="danger" data-memory-action="delete_all">'
        "Delete All Memory</button>"
        "</div>"
    )


def _render_control(control: SettingsShellControl) -> str:
    label = f'<label for="{_escape(control.control_id)}">{_escape(control.label)}</label>'
    disabled = " disabled" if not control.enabled else ""
    if control.control_type == "select":
        options = "\n".join(
            _render_option(value, option_label, selected=value == str(control.value))
            for value, option_label in control.options
        )
        field = (
            f'<select id="{_escape(control.control_id)}" name="{_escape(control.control_id)}"'
            f"{disabled}>{options}</select>"
        )
    elif control.control_type == "checkbox":
        checked = " checked" if bool(control.value) else ""
        field = (
            f'<input id="{_escape(control.control_id)}" name="{_escape(control.control_id)}"'
            f' type="checkbox"{checked}{disabled}>'
        )
    else:
        input_type = "number" if control.control_type == "number" else "text"
        input_attributes = _number_input_attributes(control.control_id)
        field = (
            f'<input id="{_escape(control.control_id)}" name="{_escape(control.control_id)}"'
            f' type="{input_type}" value="{_escape(str(control.value))}"'
            f"{input_attributes}{disabled}>"
        )
    help_text = (
        f'<div class="field-help" id="{_escape(control.control_id)}-help">'
        f"{_escape(control.help_text)}</div>"
        if control.help_text
        else ""
    )
    return f'<div class="field">{label}<div>{field}{help_text}</div></div>'


def _render_option(value: str, label: str, *, selected: bool) -> str:
    selected_attr = " selected" if selected else ""
    return f'<option value="{_escape(value)}"{selected_attr}>{_escape(label)}</option>'


def _number_input_attributes(control_id: str) -> str:
    if control_id == "confirmation_timeout_seconds":
        return ' min="1" max="300" step="1"'
    if control_id == "diagnostic_max_files":
        return ' min="1" max="100" step="1"'
    if control_id in {"diagnostic_max_file_bytes", "diagnostic_max_total_bytes"}:
        return ' min="1024" max="10485760" step="1024"'
    if control_id == "telemetry_max_events":
        return ' min="1" max="100000" step="1"'
    if control_id == "telemetry_max_file_bytes":
        return ' min="1024" max="10485760" step="1024"'
    if control_id == "screen_observe_interval_ms":
        return ' min="100" max="60000" step="100"'
    if control_id == "screen_max_frame_bytes":
        return ' min="0" max="10485760" step="1024"'
    if control_id == "screen_max_text_blocks":
        return ' min="0" max="200" step="1"'
    if control_id == "screen_max_metadata_items":
        return ' min="1" max="1000" step="1"'
    if control_id == "uia_max_elements":
        return ' min="0" max="200" step="1"'
    if control_id == "ui_inspect_max_candidates":
        return ' min="1" max="20" step="1"'
    if control_id == "wake_word_confidence_threshold":
        return ' min="0" max="1" step="0.01"'
    if control_id == "wake_word_cooldown_seconds":
        return ' min="1" max="300" step="1"'
    if control_id == "audio_sample_rate":
        return ' min="8000" max="96000" step="1000"'
    if control_id == "audio_channels":
        return ' min="1" max="8" step="1"'
    if control_id == "audio_sample_width":
        return ' min="1" max="4" step="1"'
    if control_id == "audio_frame_duration_ms":
        return ' min="5" max="200" step="5"'
    if control_id == "audio_buffer_frames":
        return ' min="1" max="500" step="1"'
    if control_id == "audio_output_jitter_buffer_ms":
        return ' min="0" max="1000" step="10"'
    return ""


def _escape(value: str) -> str:
    return html.escape(value, quote=True)


def _list_audio_devices_for(enumerator: AudioDeviceEnumerator) -> AudioDeviceCatalog:
    try:
        return enumerator.list_devices()
    except Exception:
        return AudioDeviceCatalog(error="audio device enumeration failed")


def validate_settings_updates(updates: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    for key, value in updates.items():
        field_name = _normalize_field_name(key)
        if field_name is None:
            raise SettingsValidationError(f"{key}: setting is not supported")
        normalized[field_name] = _validate_field(field_name, value)
    return normalized


def _normalize_field_name(key: str) -> str | None:
    stripped = key.strip()
    if stripped in SETTINGS_FIELD_ENV_KEYS:
        return stripped
    for field_name, env_key in SETTINGS_FIELD_ENV_KEYS.items():
        if stripped == env_key:
            return field_name
    return None


def _validate_field(field_name: str, value: Any) -> Any:
    if field_name == "model_preset":
        preset = model_preset_id_for_value(value)
        if not preset:
            allowed = ", ".join(label for _, label in MODEL_PRESET_OPTIONS)
            raise SettingsValidationError(f"{field_name}: model preset must be one of {allowed}")
        return preset
    if field_name == "model":
        preset = model_preset_id_for_value(value)
        if not preset:
            allowed = ", ".join(label for _, label in MODEL_PRESET_OPTIONS)
            raise SettingsValidationError(f"{field_name}: model must be one of {allowed}")
        return model_for_preset(preset)
    if field_name == "voice_input_mode":
        mode = normalize_voice_input_mode(value, default="")
        if not mode:
            allowed = ", ".join(mode_id for mode_id, _label in VOICE_INPUT_MODE_OPTIONS)
            raise SettingsValidationError(f"{field_name}: mode must be one of {allowed}")
        return mode
    if field_name == "push_to_talk_hotkey":
        return _required_text(field_name, value, max_length=80)
    if field_name == "wake_word":
        return _required_text(field_name, value, max_length=80)
    if field_name == "wake_word_provider":
        provider = _required_text(field_name, value, max_length=40).casefold()
        if provider not in ALLOWED_WAKE_WORD_PROVIDERS:
            allowed = ", ".join(ALLOWED_WAKE_WORD_PROVIDERS)
            raise SettingsValidationError(f"{field_name}: provider must be one of {allowed}")
        return provider
    if field_name == "wake_word_model_path":
        return _optional_text(value, max_length=260)
    if field_name == "wake_word_inference_framework":
        framework = _required_text(field_name, value, max_length=20).casefold()
        if framework not in {"onnx", "tflite"}:
            raise SettingsValidationError(f"{field_name}: framework must be onnx or tflite")
        return framework
    if field_name == "desktop_shell_backend":
        backend = _required_text(field_name, value, max_length=40).casefold()
        if backend not in ALLOWED_DESKTOP_SHELL_BACKENDS:
            allowed = ", ".join(ALLOWED_DESKTOP_SHELL_BACKENDS)
            raise SettingsValidationError(f"{field_name}: backend must be one of {allowed}")
        return backend
    if field_name == "screen_capture_provider":
        provider = _required_text(field_name, value, max_length=40).casefold()
        if provider not in ALLOWED_SCREEN_CAPTURE_PROVIDERS:
            allowed = ", ".join(ALLOWED_SCREEN_CAPTURE_PROVIDERS)
            raise SettingsValidationError(f"{field_name}: provider must be one of {allowed}")
        return provider
    if field_name == "ocr_provider":
        provider = _required_text(field_name, value, max_length=40).casefold()
        if provider not in ALLOWED_OCR_PROVIDERS:
            allowed = ", ".join(ALLOWED_OCR_PROVIDERS)
            raise SettingsValidationError(f"{field_name}: provider must be one of {allowed}")
        return provider
    if field_name in {"audio_input_device", "audio_output_device"}:
        return _optional_text(value, max_length=200)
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
        return _bool_value(field_name, value)
    if field_name == "audio_sample_rate":
        return _bounded_int(field_name, value, minimum=8000, maximum=96000)
    if field_name == "audio_channels":
        return _bounded_int(field_name, value, minimum=1, maximum=8)
    if field_name == "audio_sample_width":
        parsed_width = _bounded_int(field_name, value, minimum=1, maximum=4)
        if parsed_width not in {1, 2, 4}:
            raise SettingsValidationError(f"{field_name}: value must be 1, 2 or 4")
        return parsed_width
    if field_name == "audio_frame_duration_ms":
        return _bounded_int(field_name, value, minimum=5, maximum=200)
    if field_name == "audio_buffer_frames":
        return _bounded_int(field_name, value, minimum=1, maximum=500)
    if field_name == "audio_output_jitter_buffer_ms":
        return _bounded_int(field_name, value, minimum=0, maximum=1000)
    if field_name in {
        "wake_word_confidence_threshold",
        "wake_word_cooldown_seconds",
        "confirmation_timeout_seconds",
    }:
        return _bounded_float(field_name, value)
    if field_name == "diagnostic_export_path":
        return _required_text(field_name, value, max_length=260)
    if field_name == "telemetry_path":
        return _required_text(field_name, value, max_length=260)
    if field_name == "diagnostic_max_files":
        return _bounded_int(field_name, value, minimum=1, maximum=100)
    if field_name in {"diagnostic_max_file_bytes", "diagnostic_max_total_bytes"}:
        return _bounded_int(field_name, value, minimum=1024, maximum=10 * 1024 * 1024)
    if field_name == "telemetry_max_events":
        return _bounded_int(field_name, value, minimum=1, maximum=100000)
    if field_name == "telemetry_max_file_bytes":
        return _bounded_int(field_name, value, minimum=1024, maximum=10 * 1024 * 1024)
    if field_name == "screen_observe_interval_ms":
        return _bounded_int(field_name, value, minimum=100, maximum=60000)
    if field_name == "screen_max_frame_bytes":
        return _bounded_int(field_name, value, minimum=0, maximum=10 * 1024 * 1024)
    if field_name == "screen_max_text_blocks":
        return _bounded_int(field_name, value, minimum=0, maximum=200)
    if field_name == "screen_max_metadata_items":
        return _bounded_int(field_name, value, minimum=1, maximum=1000)
    if field_name == "uia_max_elements":
        return _bounded_int(field_name, value, minimum=0, maximum=200)
    if field_name == "ui_inspect_max_candidates":
        return _bounded_int(field_name, value, minimum=1, maximum=20)
    raise SettingsValidationError(f"{field_name}: setting is not supported")


def _required_text(field_name: str, value: Any, *, max_length: int) -> str:
    if not isinstance(value, str):
        raise SettingsValidationError(f"{field_name}: value must be text")
    cleaned = value.strip()
    if not cleaned:
        raise SettingsValidationError(f"{field_name}: value cannot be empty")
    if len(cleaned) > max_length or _has_control_characters(cleaned):
        raise SettingsValidationError(f"{field_name}: value is not valid")
    return cleaned


def _optional_text(value: Any, *, max_length: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise SettingsValidationError("device: value must be text")
    cleaned = value.strip()
    if len(cleaned) > max_length or _has_control_characters(cleaned):
        raise SettingsValidationError("device: value is not valid")
    return cleaned


def _bool_value(field_name: str, value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if normalized in {"1", "true", "yes", "y", "on"}:
            return True
        if normalized in {"0", "false", "no", "n", "off"}:
            return False
    raise SettingsValidationError(f"{field_name}: value must be a boolean")


def _bounded_float(field_name: str, value: Any) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise SettingsValidationError(f"{field_name}: value must be numeric") from exc
    minimum = 0.0 if field_name == "wake_word_confidence_threshold" else 1.0
    maximum = 1.0 if field_name == "wake_word_confidence_threshold" else 300.0
    if parsed < minimum or parsed > maximum:
        raise SettingsValidationError(
            f"{field_name}: value must be between {minimum} and {maximum}"
        )
    return parsed


def _bounded_int(field_name: str, value: Any, *, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise SettingsValidationError(f"{field_name}: value must be an integer") from exc
    if parsed < minimum or parsed > maximum:
        raise SettingsValidationError(
            f"{field_name}: value must be between {minimum} and {maximum}"
        )
    return parsed


def _has_control_characters(value: str) -> bool:
    return any(ord(character) < 32 for character in value)
