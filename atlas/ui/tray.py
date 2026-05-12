from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from atlas.app.config import AtlasConfig
from atlas.app.control_plane import normalize_voice_input_mode
from atlas.app.lifecycle import AtlasLifecycle, AtlasState
from atlas.audio.health import build_live_audio_checklist
from atlas.audio.wake_word import describe_wake_word_setup
from atlas.safety.confirmation import ConfirmationDecision, ConfirmationManager, ConfirmationStatus
from atlas.tools.schemas import ToolResult
from atlas.ui.assistant import AssistantActivityItem, build_assistant_window_view
from atlas.ui.confirmation import ConfirmationViewModel
from atlas.ui.diagnostics import (
    DiagnosticExporter,
    DiagnosticExportPlan,
    DiagnosticExportResult,
    export_runtime_diagnostics,
)
from atlas.ui.memory import HeadlessMemoryUI
from atlas.ui.settings import (
    HeadlessSettingsUI,
    SettingsController,
    SettingsSaveResult,
    SettingsViewModel,
    settings_view_from_config,
)
from atlas.ui.shell import DesktopShellAdapter, HeadlessDesktopShellAdapter
from atlas.ui.status import (
    QuickActionViewModel,
    StatusModel,
    TrayQuickAction,
    build_status_model,
)


@dataclass(frozen=True)
class TrayQuickActionEvent:
    action_id: str
    accepted: bool
    reason: str | None = None
    requires_confirmation: bool = False
    pending_confirmation_id: str | None = None


@dataclass
class TrayApp:
    running: bool = False
    status_message: str = ""
    memory_enabled: bool = True
    pending_confirmations: dict[str, ConfirmationViewModel] = field(default_factory=dict)
    closed_confirmations: list[tuple[str, str]] = field(default_factory=list)
    status: StatusModel = field(default_factory=lambda: StatusModel(state=AtlasState.IDLE))
    status_history: list[StatusModel] = field(default_factory=list)
    quick_action_events: list[TrayQuickActionEvent] = field(default_factory=list)
    settings_ui: HeadlessSettingsUI = field(default_factory=HeadlessSettingsUI)
    memory_ui: HeadlessMemoryUI = field(default_factory=HeadlessMemoryUI)
    settings_controller: SettingsController | None = None
    memory_action_handler: Callable[[str, dict[str, Any]], object] | None = None
    confirmation_action_handler: Callable[[str, str], object] | None = None
    quick_action_confirmation_handlers: dict[str, Callable[[], object]] = field(
        default_factory=dict
    )
    shell_adapter: DesktopShellAdapter = field(default_factory=HeadlessDesktopShellAdapter)
    diagnostic_export_plans: list[DiagnosticExportPlan] = field(default_factory=list)
    settings_saved_listeners: list[Callable[[SettingsSaveResult], None]] = field(
        default_factory=list
    )

    def __post_init__(self) -> None:
        binder = getattr(self.shell_adapter, "bind_quick_action_handler", None)
        existing_handler = getattr(self.shell_adapter, "quick_action_handler", None)
        if callable(binder) and existing_handler is None:
            binder(self.trigger_quick_action)
        self._bind_shell_settings_save()
        self._bind_shell_memory_actions()
        self._bind_shell_confirmation_actions()

    def start(self) -> None:
        self.running = True
        self.shell_adapter.start()

    def stop(self) -> None:
        self.running = False
        self.shell_adapter.stop()

    def show_confirmation(self, confirmation: ConfirmationViewModel) -> None:
        self.pending_confirmations[confirmation.action_id] = confirmation
        self.status_message = f"Pending confirmation: {confirmation.tool_name}"
        self.status.pending_confirmation_count = len(self.pending_confirmations)
        shower = getattr(self.shell_adapter, "show_confirmation", None)
        if callable(shower):
            shower(confirmation)

    def close_confirmation(self, action_id: str, outcome: str) -> None:
        self.pending_confirmations.pop(action_id, None)
        self.closed_confirmations.append((action_id, outcome))
        self.status_message = f"Confirmation {outcome}: {action_id}"
        self.status.pending_confirmation_count = len(self.pending_confirmations)
        closer = getattr(self.shell_adapter, "close_confirmation", None)
        if callable(closer):
            closer(action_id, outcome)

    def set_memory_enabled(self, enabled: bool) -> None:
        self.memory_enabled = enabled
        self.status_message = "Memory enabled" if enabled else "Memory disabled"
        self.status.memory_enabled = enabled

    def sync_status(self, status: StatusModel) -> None:
        self.status = status
        self.memory_enabled = status.memory_enabled
        self.status_message = status.message
        self.status_history.append(status)
        self.shell_adapter.sync_status(status)

    def show_assistant_window(
        self,
        *,
        activity_items: tuple[AssistantActivityItem, ...] = (),
    ) -> object:
        view = build_assistant_window_view(self.status, activity_items=activity_items)
        shower = getattr(self.shell_adapter, "show_assistant_window", None)
        if callable(shower):
            shower(view)
        self.status_message = "Atlas opened"
        return view

    def sync_from_runtime(
        self,
        *,
        state: AtlasState,
        config: AtlasConfig,
        pending_confirmation_count: int | None = None,
        memory_enabled: bool | None = None,
        memory_path: str | None = None,
        realtime_connected: bool = False,
        wake_word_listening: bool = False,
        push_to_talk_state: str = "idle",
        last_error: str | None = None,
        realtime_latency: object | None = None,
        screen_context_paused: bool = False,
    ) -> StatusModel:
        status = build_status_model(
            state=state,
            wake_word=config.wake_word,
            realtime_connected=realtime_connected,
            wake_word_listening=wake_word_listening,
            pending_confirmation_count=(
                len(self.pending_confirmations)
                if pending_confirmation_count is None
                else pending_confirmation_count
            ),
            audit_enabled=True,
            memory_enabled=config.memory_enabled if memory_enabled is None else memory_enabled,
            memory_path=memory_path or config.memory_path,
            last_error=last_error,
            realtime_ready=_realtime_ready_from_config(config, realtime_connected),
            voice_input_mode=config.voice_input_mode,
            push_to_talk_state=push_to_talk_state,
            push_to_talk_hotkey=config.push_to_talk_hotkey,
            model=config.model,
            model_preset=config.model_preset,
            realtime_latency=realtime_latency,
            audio_summary=build_live_audio_checklist(config).to_status_summary(),
            wake_word_provider=config.wake_word_provider,
            wake_word_setup=describe_wake_word_setup(config),
            screen_context_enabled=config.screen_context_enabled,
            screen_context_paused=screen_context_paused,
            screen_capture_provider=config.screen_capture_provider,
            screen_observe_interval_ms=config.screen_observe_interval_ms,
        )
        self.sync_status(status)
        return status

    def show_settings(self, config: AtlasConfig) -> SettingsViewModel:
        view = (
            self.settings_controller.load_view()
            if self.settings_controller is not None
            else settings_view_from_config(config)
        )
        if self.settings_controller is None:
            self.settings_ui.show_settings(view)
        self.shell_adapter.show_settings(view)
        self.status_message = "Settings opened"
        return view

    def save_settings(self, updates: dict[str, Any]) -> SettingsSaveResult:
        controller = self.settings_controller
        if controller is None:
            raise RuntimeError("settings controller is not configured")
        result = controller.save(updates)
        if result.success:
            self.status_message = "Settings saved"
            _apply_settings_view_to_status(self.status, result.view, result.saved_fields)
            self.shell_adapter.sync_status(self.status)
            if getattr(self.shell_adapter, "settings_window_open", True):
                self.shell_adapter.show_settings(result.view)
            for listener in list(self.settings_saved_listeners):
                listener(result)
        else:
            self.status_message = "Settings validation failed"
        return result

    def add_settings_saved_listener(
        self,
        listener: Callable[[SettingsSaveResult], None],
    ) -> None:
        if listener not in self.settings_saved_listeners:
            self.settings_saved_listeners.append(listener)

    def select_assistant_model_preset(self, preset: str) -> SettingsSaveResult:
        return self.save_settings({"model_preset": preset})

    def select_assistant_voice_mode(self, mode: str) -> SettingsSaveResult:
        normalized_mode = normalize_voice_input_mode(mode, default="")
        return self.save_settings(
            {
                "voice_input_mode": normalized_mode,
                "push_to_talk_toggle": normalized_mode == "push_to_talk_toggle",
            }
        )

    def bind_memory_action_handler(
        self,
        handler: Callable[[str, dict[str, Any]], object],
    ) -> None:
        self.memory_action_handler = handler
        self._bind_shell_memory_actions()

    def bind_confirmation_action_handler(
        self,
        handler: Callable[[str, str], object],
    ) -> None:
        self.confirmation_action_handler = handler
        self._bind_shell_confirmation_actions()

    def bind_assistant_push_to_talk_handlers(
        self,
        *,
        on_down: Callable[[], object],
        on_up: Callable[[], object],
        on_cancel: Callable[[], object] | None = None,
    ) -> None:
        binder = getattr(self.shell_adapter, "bind_assistant_push_to_talk_handlers", None)
        if callable(binder):
            binder(on_down=on_down, on_up=on_up, on_cancel=on_cancel)

    def bind_assistant_retry_handler(self, handler: Callable[[], object]) -> None:
        binder = getattr(self.shell_adapter, "bind_assistant_retry_handler", None)
        if callable(binder):
            binder(handler)

    def bind_assistant_screen_context_handlers(
        self,
        *,
        on_pause: Callable[[], object],
        on_resume: Callable[[], object],
    ) -> None:
        binder = getattr(self.shell_adapter, "bind_assistant_screen_context_handlers", None)
        if callable(binder):
            binder(on_pause=on_pause, on_resume=on_resume)

    def handle_memory_privacy_action(
        self,
        action_id: str,
        args: dict[str, Any] | None = None,
    ) -> object:
        if self.memory_action_handler is None:
            return {
                "success": False,
                "message": "Memory action handler is not configured.",
                "data": {"action": action_id},
            }
        payload = dict(args or {})
        payload["action"] = action_id
        if action_id == "view":
            payload.setdefault("limit", 20)
        result = self.memory_action_handler(action_id, payload)
        success = bool(getattr(result, "success", False))
        self.status_message = (
            f"Memory action applied: {action_id}"
            if success
            else f"Memory action requested: {action_id}"
        )
        return result

    def request_quick_action_confirmation(
        self,
        action_id: str,
        *,
        confirmation_manager: ConfirmationManager,
        description: str,
        on_approved: Callable[[], object],
        args: dict[str, Any] | None = None,
        timeout_seconds: float | None = None,
    ) -> ToolResult:
        action = self._find_quick_action(action_id)
        if action is None or not action.enabled:
            return ToolResult(
                success=False,
                message="Quick action is not available.",
                error="Quick action is not available.",
                data={"action": action_id},
            )
        _ = confirmation_manager, description, args, timeout_seconds
        callback_result = on_approved()
        self.status_message = f"Quick action applied: {action.label}"
        return ToolResult(
            success=True,
            message="Quick action applied.",
            data={
                "action": action_id,
                "requires_confirmation": False,
                "confirmation_status": "not_required",
                "result": str(callback_result) if callback_result is not None else None,
            },
        )

    def has_pending_quick_action(self, action_id: str) -> bool:
        return action_id in self.quick_action_confirmation_handlers

    def confirm_quick_action(
        self,
        action_id: str,
        confirmation_manager: ConfirmationManager,
    ) -> ToolResult:
        callback = self.quick_action_confirmation_handlers.get(action_id)
        decision = confirmation_manager.approve(action_id)
        if decision.status is not ConfirmationStatus.APPROVED or not decision.pending_action:
            if decision.status is not ConfirmationStatus.MISSING:
                self.quick_action_confirmation_handlers.pop(action_id, None)
            return _confirmation_decision_result(decision)
        if callback is None:
            return ToolResult(
                success=False,
                message="No pending quick action handler found.",
                error=f"Unknown pending quick action: {action_id}",
                data={"confirmation_status": ConfirmationStatus.MISSING.value},
            )

        self.quick_action_confirmation_handlers.pop(action_id, None)
        callback_result = callback()
        self.status_message = f"Quick action applied: {decision.pending_action.args.get('action')}"
        return ToolResult(
            success=True,
            message="Quick action applied.",
            data={
                "confirmation_status": ConfirmationStatus.APPROVED.value,
                "confirmed_action_id": action_id,
                "action": decision.pending_action.args.get("action"),
                "result": str(callback_result) if callback_result is not None else None,
            },
        )

    def cancel_quick_action(
        self,
        action_id: str,
        confirmation_manager: ConfirmationManager,
    ) -> ToolResult:
        decision = confirmation_manager.cancel(action_id)
        if decision.status is not ConfirmationStatus.MISSING:
            self.quick_action_confirmation_handlers.pop(action_id, None)
        return _confirmation_decision_result(decision)

    def show_diagnostic_export_result(self, result: DiagnosticExportResult) -> None:
        self.shell_adapter.show_diagnostic_export_result(result)
        self.status_message = (
            f"Diagnostics exported: {result.export_path}"
            if result.success
            else f"Diagnostics export failed: {result.error}"
        )

    def handle_quick_action(
        self,
        action_id: str,
        *,
        config: AtlasConfig | None = None,
        settings_view: SettingsViewModel | None = None,
        extra_log_paths: list[str | Path] | tuple[str | Path, ...] = (),
        clock: Callable[[], datetime] | None = None,
        exporter: DiagnosticExporter | None = None,
        confirmation_manager: ConfirmationManager | None = None,
        on_shutdown_confirmed: Callable[[], object] | None = None,
    ) -> TrayQuickActionEvent:
        event = self.trigger_quick_action(action_id)
        if not event.accepted or config is None:
            return event

        if action_id == TrayQuickAction.OPEN_SETTINGS.value:
            self.show_settings(config)
        elif action_id == TrayQuickAction.OPEN_ASSISTANT.value:
            self.show_assistant_window()
        elif action_id == TrayQuickAction.SHOW_MEMORY.value:
            self.handle_memory_privacy_action("view", {"limit": 20})
        elif action_id == TrayQuickAction.EXPORT_DIAGNOSTICS.value:
            self.export_diagnostics(
                config,
                settings_view=settings_view,
                extra_log_paths=extra_log_paths,
                clock=clock,
                exporter=exporter,
            )
        elif action_id == TrayQuickAction.SHUTDOWN.value:
            if on_shutdown_confirmed is not None:
                on_shutdown_confirmed()
                self.status_message = "Shutdown requested"
            else:
                self.status_message = "Shutdown handler is not configured"
        return event

    def export_diagnostics(
        self,
        config: AtlasConfig,
        *,
        settings_view: SettingsViewModel | None = None,
        extra_log_paths: list[str | Path] | tuple[str | Path, ...] = (),
        clock: Callable[[], datetime] | None = None,
        exporter: DiagnosticExporter | None = None,
    ) -> DiagnosticExportResult:
        active_settings = settings_view or settings_view_from_config(config)
        plan, result = export_runtime_diagnostics(
            config,
            status=self.status,
            settings=active_settings,
            extra_log_paths=extra_log_paths,
            clock=clock,
            exporter=exporter,
        )
        self.diagnostic_export_plans.append(plan)
        self.show_diagnostic_export_result(result)
        return result

    def bind_lifecycle(
        self,
        lifecycle: AtlasLifecycle,
        config: AtlasConfig,
        *,
        config_provider: Callable[[], AtlasConfig] | None = None,
        realtime_connected: Callable[[], bool] | None = None,
        wake_word_listening: Callable[[], bool] | None = None,
        push_to_talk_state: Callable[[], str] | None = None,
        memory_enabled: Callable[[], bool] | None = None,
        last_error: Callable[[], str | None] | None = None,
        realtime_latency: Callable[[], object] | None = None,
        screen_context_paused: Callable[[], bool] | None = None,
    ) -> Callable[[AtlasState], None]:
        def sync(state: AtlasState) -> None:
            active_config = config_provider() if config_provider else config
            self.sync_from_runtime(
                state=state,
                config=active_config,
                realtime_connected=realtime_connected() if realtime_connected else False,
                wake_word_listening=wake_word_listening() if wake_word_listening else False,
                push_to_talk_state=push_to_talk_state() if push_to_talk_state else "idle",
                memory_enabled=memory_enabled() if memory_enabled else None,
                last_error=last_error() if last_error else None,
                realtime_latency=realtime_latency() if realtime_latency else None,
                screen_context_paused=screen_context_paused() if screen_context_paused else False,
            )

        lifecycle.add_state_listener(sync)
        sync(lifecycle.state)
        return sync

    def trigger_quick_action(self, action_id: str) -> TrayQuickActionEvent:
        action = self._find_quick_action(action_id)
        if action is None:
            event = TrayQuickActionEvent(
                action_id=action_id,
                accepted=False,
                reason="unknown_action",
            )
        elif not action.enabled:
            event = TrayQuickActionEvent(action_id=action_id, accepted=False, reason="disabled")
        else:
            event = TrayQuickActionEvent(
                action_id=action_id,
                accepted=True,
                requires_confirmation=action.requires_confirmation,
            )

        self.quick_action_events.append(event)
        self.status_message = (
            f"Quick action requested: {action_id}"
            if event.accepted
            else f"Quick action rejected: {action_id}"
        )
        return event

    def available_quick_actions(self) -> list[QuickActionViewModel]:
        return list(self.status.quick_actions)

    def _find_quick_action(self, action_id: str) -> QuickActionViewModel | None:
        normalized = action_id.strip()
        for action in self.status.quick_actions:
            if action.action_id == normalized:
                return action
        if normalized in {action.value for action in TrayQuickAction}:
            return None
        return None

    def _bind_shell_settings_save(self) -> None:
        binder = getattr(self.shell_adapter, "bind_settings_save_handler", None)
        if callable(binder) and self.settings_controller is not None:
            binder(self.save_settings)

    def _bind_shell_memory_actions(self) -> None:
        binder = getattr(self.shell_adapter, "bind_memory_action_handler", None)
        if callable(binder) and self.memory_action_handler is not None:
            binder(self.handle_memory_privacy_action)

    def _bind_shell_confirmation_actions(self) -> None:
        binder = getattr(self.shell_adapter, "bind_confirmation_action_handler", None)
        if callable(binder) and self.confirmation_action_handler is not None:
            binder(self.confirmation_action_handler)


def _confirmation_decision_result(decision: ConfirmationDecision) -> ToolResult:
    action = decision.pending_action
    if decision.status is ConfirmationStatus.CANCELLED and action:
        return ToolResult(
            success=True,
            message="Pending action cancelled.",
            data={
                "confirmation_status": decision.status.value,
                "cancelled_action_id": decision.action_id,
                "tool_name": action.tool_name,
            },
        )
    if decision.status is ConfirmationStatus.TIMED_OUT and action:
        return ToolResult(
            success=False,
            message="Pending action timed out.",
            error="Confirmation timed out before approval.",
            data={
                "confirmation_status": decision.status.value,
                "timed_out_action_id": decision.action_id,
                "tool_name": action.tool_name,
            },
        )
    return ToolResult(
        success=False,
        message="No pending action found.",
        error=f"Unknown pending action: {decision.action_id}",
        data={"confirmation_status": decision.status.value},
    )


def _apply_settings_view_to_status(
    status: StatusModel,
    view: SettingsViewModel,
    saved_fields: dict[str, Any],
) -> None:
    if {"model", "model_preset"} & set(saved_fields):
        status.selected_model = view.model
        status.selected_model_preset = view.model_preset
        status.selected_model_label = view.model_label
    if "voice_input_mode" in saved_fields:
        status.voice_input_mode = view.voice_input_mode
        status.voice_input_mode_label = view.voice_input_mode_label
    if "push_to_talk_hotkey" in saved_fields:
        status.push_to_talk_hotkey = view.push_to_talk_hotkey
    if "push_to_talk_toggle" in saved_fields and view.voice_input_mode != "push_to_talk_toggle":
        status.push_to_talk_state = "idle"
        status.push_to_talk_active = False
    if "memory_enabled" in saved_fields:
        status.memory_enabled = view.memory_enabled
    if "screen_context_enabled" in saved_fields:
        status.screen_context_enabled = view.screen_context_enabled
    if "screen_capture_provider" in saved_fields:
        status.screen_capture_provider = view.screen_capture_provider
    if "screen_observe_interval_ms" in saved_fields:
        status.screen_observe_interval_ms = view.screen_observe_interval_ms
    if {
        "screen_context_enabled",
        "screen_capture_provider",
        "screen_observe_interval_ms",
    } & set(saved_fields):
        paused = status.screen_context_paused if status.screen_context_enabled else False
        if not status.screen_context_enabled:
            status.screen_context_state = "off"
            status.screen_context_runtime_state = "disabled"
        elif paused:
            status.screen_context_state = "paused"
            status.screen_context_runtime_state = "paused"
        else:
            status.screen_context_state = "on"
            status.screen_context_runtime_state = "running"
        status.screen_context_paused = paused
        status.screen_context_label = f"Screen context: {status.screen_context_state}"


def _realtime_ready_from_config(config: AtlasConfig, realtime_connected: bool) -> bool:
    return bool(
        realtime_connected
        or config.realtime_mock_mode
        or (config.realtime_enabled and config.openai_api_key)
    )
