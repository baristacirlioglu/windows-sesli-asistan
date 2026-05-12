from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from atlas.app.control_plane import (
    DEFAULT_MODEL,
    DEFAULT_MODEL_PRESET,
    DEFAULT_VOICE_INPUT_MODE,
    model_label_for_model,
    model_preset_for_model,
    model_preset_id_for_value,
    normalize_voice_input_mode,
    voice_input_mode_label,
)
from atlas.app.errors import user_facing_error_message
from atlas.app.lifecycle import AtlasState


class TrayIndicator(StrEnum):
    IDLE = "idle"
    LISTENING = "listening"
    ACTIVE = "active"
    SLEEPING = "sleeping"
    ERROR = "error"
    SHUTTING_DOWN = "shutting_down"


class TrayQuickAction(StrEnum):
    OPEN_ASSISTANT = "open_assistant"
    OPEN_SETTINGS = "open_settings"
    SHOW_MEMORY = "show_memory"
    PAUSE_SCREEN_CONTEXT = "pause_screen_context"
    RESUME_SCREEN_CONTEXT = "resume_screen_context"
    SLEEP = "sleep"
    WAKE = "wake"
    EXPORT_DIAGNOSTICS = "export_diagnostics"
    SHUTDOWN = "shutdown"


@dataclass(frozen=True)
class QuickActionViewModel:
    action_id: str
    label: str
    enabled: bool
    description: str = ""
    destructive: bool = False
    requires_confirmation: bool = False


@dataclass
class StatusModel:
    state: AtlasState
    indicator: TrayIndicator = TrayIndicator.IDLE
    message: str = ""
    pending_confirmation_count: int = 0
    audit_enabled: bool = True
    memory_enabled: bool = True
    memory_path: str | None = None
    realtime_connected: bool = False
    realtime_ready: bool = False
    wake_word_listening: bool = False
    voice_input_mode: str = DEFAULT_VOICE_INPUT_MODE
    voice_input_mode_label: str = "Wake word"
    push_to_talk_state: str = "idle"
    push_to_talk_active: bool = False
    push_to_talk_hotkey: str | None = None
    selected_model: str = DEFAULT_MODEL
    selected_model_preset: str | None = DEFAULT_MODEL_PRESET
    selected_model_label: str = "GPT Mini"
    realtime_latency: dict[str, Any] = field(default_factory=dict)
    last_error: str | None = None
    user_error: str | None = None
    audio_summary: dict[str, Any] = field(default_factory=dict)
    wake_word_provider: str = "mock"
    wake_word_active_provider: str = "mock"
    wake_word_setup_label: str = "Mock wake word active"
    wake_word_setup_hint: str = ""
    wake_word_mock_fallback_active: bool = False
    screen_context_enabled: bool = False
    screen_context_paused: bool = False
    screen_context_state: str = "off"
    screen_context_runtime_state: str = "disabled"
    screen_context_label: str = "Screen context: off"
    screen_capture_provider: str = "fake"
    screen_observe_interval_ms: int = 1000
    quick_actions: list[QuickActionViewModel] = field(default_factory=list)


def build_status_model(
    *,
    state: AtlasState,
    wake_word: str,
    realtime_connected: bool = False,
    wake_word_listening: bool = False,
    pending_confirmation_count: int = 0,
    audit_enabled: bool = True,
    memory_enabled: bool = True,
    memory_path: str | None = None,
    last_error: str | None = None,
    realtime_ready: bool = False,
    voice_input_mode: str = DEFAULT_VOICE_INPUT_MODE,
    push_to_talk_state: str = "idle",
    push_to_talk_hotkey: str | None = None,
    model: str = DEFAULT_MODEL,
    model_preset: str | None = DEFAULT_MODEL_PRESET,
    realtime_latency: Mapping[str, Any] | object | None = None,
    audio_summary: Mapping[str, Any] | object | None = None,
    wake_word_provider: str = "mock",
    wake_word_setup: Mapping[str, Any] | object | None = None,
    screen_context_enabled: bool = False,
    screen_context_paused: bool = False,
    screen_capture_provider: str = "fake",
    screen_observe_interval_ms: int = 1000,
) -> StatusModel:
    indicator = _indicator_for_state(state, last_error=last_error)
    normalized_voice_mode = normalize_voice_input_mode(voice_input_mode)
    normalized_push_to_talk_state = _normalize_push_to_talk_state(push_to_talk_state)
    user_error = user_facing_error_message(last_error)
    screen_state = _screen_context_state(
        enabled=screen_context_enabled,
        paused=screen_context_paused,
    )
    screen_runtime_state = _screen_context_runtime_state(
        enabled=screen_context_enabled,
        paused=screen_context_paused,
    )
    wake_setup = _wake_word_setup_payload(
        wake_word_setup,
        fallback_provider=wake_word_provider,
    )
    selected_model = model or DEFAULT_MODEL
    selected_model_preset = model_preset_for_model(selected_model)
    if selected_model_preset is None and not model:
        selected_model_preset = model_preset_id_for_value(model_preset)
    selected_model_label = model_label_for_model(selected_model)
    message = _message_for_indicator(
        indicator,
        wake_word=wake_word,
        pending_confirmation_count=pending_confirmation_count,
        last_error=user_error,
        voice_input_mode=normalized_voice_mode,
        push_to_talk_state=normalized_push_to_talk_state,
    )
    quick_actions = _quick_actions_for_indicator(
        indicator,
        memory_enabled=memory_enabled,
        screen_context_enabled=screen_context_enabled,
        screen_context_paused=screen_context_paused,
    )
    return StatusModel(
        state=state,
        indicator=indicator,
        message=message,
        pending_confirmation_count=pending_confirmation_count,
        audit_enabled=audit_enabled,
        memory_enabled=memory_enabled,
        memory_path=memory_path,
        realtime_connected=realtime_connected,
        realtime_ready=realtime_ready,
        wake_word_listening=wake_word_listening,
        voice_input_mode=normalized_voice_mode,
        voice_input_mode_label=voice_input_mode_label(normalized_voice_mode),
        push_to_talk_state=normalized_push_to_talk_state,
        push_to_talk_active=_is_push_to_talk_active(normalized_push_to_talk_state),
        push_to_talk_hotkey=push_to_talk_hotkey,
        selected_model=selected_model,
        selected_model_preset=selected_model_preset,
        selected_model_label=selected_model_label,
        realtime_latency=_realtime_latency_payload(realtime_latency),
        last_error=last_error,
        user_error=user_error,
        audio_summary=_simple_payload(audio_summary),
        wake_word_provider=wake_word_provider,
        wake_word_active_provider=str(
            wake_setup.get("active_provider") or wake_word_provider or "mock"
        ),
        wake_word_setup_label=str(wake_setup.get("user_message") or "Mock wake word active"),
        wake_word_setup_hint=str(wake_setup.get("setup_hint") or ""),
        wake_word_mock_fallback_active=bool(wake_setup.get("mock_fallback_active")),
        screen_context_enabled=bool(screen_context_enabled),
        screen_context_paused=bool(screen_context_enabled and screen_context_paused),
        screen_context_state=screen_state,
        screen_context_runtime_state=screen_runtime_state,
        screen_context_label=f"Screen context: {screen_state}",
        screen_capture_provider=str(screen_capture_provider or "fake").strip().casefold(),
        screen_observe_interval_ms=_safe_int(screen_observe_interval_ms, default=1000),
        quick_actions=quick_actions,
    )


def _indicator_for_state(state: AtlasState, *, last_error: str | None) -> TrayIndicator:
    if last_error:
        return TrayIndicator.ERROR
    if state is AtlasState.LISTENING:
        return TrayIndicator.LISTENING
    if state is AtlasState.ACTIVE:
        return TrayIndicator.ACTIVE
    if state is AtlasState.SLEEPING:
        return TrayIndicator.SLEEPING
    if state is AtlasState.SHUTTING_DOWN:
        return TrayIndicator.SHUTTING_DOWN
    return TrayIndicator.IDLE


def _message_for_indicator(
    indicator: TrayIndicator,
    *,
    wake_word: str,
    pending_confirmation_count: int,
    last_error: str | None,
    voice_input_mode: str,
    push_to_talk_state: str,
) -> str:
    if pending_confirmation_count:
        return f"{pending_confirmation_count} confirmation pending"
    if voice_input_mode in {"push_to_talk_hold", "push_to_talk_toggle"}:
        if push_to_talk_state == "listening":
            return "Push to talk listening"
        if push_to_talk_state == "awaiting_response":
            return "Push to talk responding"
        if push_to_talk_state == "error":
            return "Push to talk needs attention"
    if indicator is TrayIndicator.LISTENING:
        return f"Listening for '{wake_word}'"
    if indicator is TrayIndicator.ACTIVE:
        return "Active session"
    if indicator is TrayIndicator.SLEEPING:
        return "Sleeping"
    if indicator is TrayIndicator.ERROR:
        return f"Error: {last_error}" if last_error else "Error"
    if indicator is TrayIndicator.SHUTTING_DOWN:
        return "Shutting down"
    return "Idle"


def _normalize_push_to_talk_state(value: str | None) -> str:
    normalized = (value or "idle").strip().casefold()
    if normalized in {"idle", "listening", "awaiting_response", "error"}:
        return normalized
    return "idle"


def _is_push_to_talk_active(state: str) -> bool:
    return state in {"listening", "awaiting_response"}


def _screen_context_state(*, enabled: bool, paused: bool) -> str:
    if not enabled:
        return "off"
    if paused:
        return "paused"
    return "on"


def _screen_context_runtime_state(*, enabled: bool, paused: bool) -> str:
    if not enabled:
        return "disabled"
    if paused:
        return "paused"
    return "running"


def _realtime_latency_payload(value: Mapping[str, Any] | object | None) -> dict[str, Any]:
    return _simple_payload(value)


def _simple_payload(value: Mapping[str, Any] | object | None) -> dict[str, Any]:
    if value is None:
        return {}
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        payload = to_dict()
        return dict(payload) if isinstance(payload, Mapping) else {"value": payload}
    if isinstance(value, Mapping):
        return dict(value)
    try:
        return {key: item for key, item in vars(value).items() if not key.startswith("_")}
    except TypeError:
        return {"value": value}


def _safe_int(value: Any, *, default: int) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return default


def _wake_word_setup_payload(
    value: Mapping[str, Any] | object | None,
    *,
    fallback_provider: str,
) -> dict[str, Any]:
    payload = _simple_payload(value)
    if payload:
        return payload
    provider = (fallback_provider or "mock").strip().casefold()
    return {
        "provider": provider,
        "active_provider": provider,
        "user_message": "Mock wake word active"
        if provider == "mock"
        else f"{provider} wake word setup not checked",
        "setup_hint": "",
        "mock_fallback_active": provider == "mock",
    }


def _quick_actions_for_indicator(
    indicator: TrayIndicator,
    *,
    memory_enabled: bool,
    screen_context_enabled: bool,
    screen_context_paused: bool,
) -> list[QuickActionViewModel]:
    is_shutting_down = indicator is TrayIndicator.SHUTTING_DOWN
    is_active_or_listening = indicator in {TrayIndicator.ACTIVE, TrayIndicator.LISTENING}
    can_wake = indicator in {TrayIndicator.IDLE, TrayIndicator.SLEEPING, TrayIndicator.ERROR}
    can_pause_screen = screen_context_enabled and not screen_context_paused and not is_shutting_down
    can_resume_screen = screen_context_enabled and screen_context_paused and not is_shutting_down

    return [
        QuickActionViewModel(
            action_id=TrayQuickAction.OPEN_ASSISTANT.value,
            label="Atlas",
            enabled=not is_shutting_down,
            description="Open the main Atlas window.",
        ),
        QuickActionViewModel(
            action_id=TrayQuickAction.OPEN_SETTINGS.value,
            label="Settings",
            enabled=not is_shutting_down,
            description="Open Atlas settings.",
        ),
        QuickActionViewModel(
            action_id=TrayQuickAction.SHOW_MEMORY.value,
            label="Memory",
            enabled=memory_enabled and not is_shutting_down,
            description="Open memory privacy controls.",
        ),
        QuickActionViewModel(
            action_id=TrayQuickAction.PAUSE_SCREEN_CONTEXT.value,
            label="Pause Screen Context",
            enabled=can_pause_screen,
            description="Pause screen context observation without changing the desktop.",
        ),
        QuickActionViewModel(
            action_id=TrayQuickAction.RESUME_SCREEN_CONTEXT.value,
            label="Resume Screen Context",
            enabled=can_resume_screen,
            description="Resume screen context observation when enabled in settings.",
        ),
        QuickActionViewModel(
            action_id=TrayQuickAction.SLEEP.value,
            label="Sleep",
            enabled=is_active_or_listening,
            description="Pause the active/listening session.",
        ),
        QuickActionViewModel(
            action_id=TrayQuickAction.WAKE.value,
            label="Wake",
            enabled=can_wake,
            description="Return Atlas to wake word listening.",
        ),
        QuickActionViewModel(
            action_id=TrayQuickAction.EXPORT_DIAGNOSTICS.value,
            label="Export Diagnostics",
            enabled=not is_shutting_down,
            description="Create a bounded, masked diagnostic bundle.",
        ),
        QuickActionViewModel(
            action_id=TrayQuickAction.SHUTDOWN.value,
            label="Quit",
            enabled=not is_shutting_down,
            description="Request graceful shutdown.",
            destructive=True,
            requires_confirmation=False,
        ),
    ]
