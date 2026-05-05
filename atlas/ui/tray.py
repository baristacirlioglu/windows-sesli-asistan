from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from atlas.app.config import AtlasConfig
from atlas.app.lifecycle import AtlasLifecycle, AtlasState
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
    shell_adapter: DesktopShellAdapter = field(default_factory=HeadlessDesktopShellAdapter)
    diagnostic_export_plans: list[DiagnosticExportPlan] = field(default_factory=list)

    def __post_init__(self) -> None:
        binder = getattr(self.shell_adapter, "bind_quick_action_handler", None)
        existing_handler = getattr(self.shell_adapter, "quick_action_handler", None)
        if callable(binder) and existing_handler is None:
            binder(self.trigger_quick_action)
        self._bind_shell_settings_save()
        self._bind_shell_memory_actions()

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

    def close_confirmation(self, action_id: str, outcome: str) -> None:
        self.pending_confirmations.pop(action_id, None)
        self.closed_confirmations.append((action_id, outcome))
        self.status_message = f"Confirmation {outcome}: {action_id}"
        self.status.pending_confirmation_count = len(self.pending_confirmations)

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
        last_error: str | None = None,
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
            self.shell_adapter.show_settings(result.view)
        else:
            self.status_message = "Settings validation failed"
        return result

    def bind_memory_action_handler(
        self,
        handler: Callable[[str, dict[str, Any]], object],
    ) -> None:
        self.memory_action_handler = handler
        self._bind_shell_memory_actions()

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
    ) -> TrayQuickActionEvent:
        event = self.trigger_quick_action(action_id)
        if not event.accepted or config is None:
            return event

        if action_id == TrayQuickAction.OPEN_SETTINGS.value:
            self.show_settings(config)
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
        realtime_connected: Callable[[], bool] | None = None,
        wake_word_listening: Callable[[], bool] | None = None,
        memory_enabled: Callable[[], bool] | None = None,
        last_error: Callable[[], str | None] | None = None,
    ) -> Callable[[AtlasState], None]:
        def sync(state: AtlasState) -> None:
            self.sync_from_runtime(
                state=state,
                config=config,
                realtime_connected=realtime_connected() if realtime_connected else False,
                wake_word_listening=wake_word_listening() if wake_word_listening else False,
                memory_enabled=memory_enabled() if memory_enabled else None,
                last_error=last_error() if last_error else None,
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
            event = TrayQuickActionEvent(action_id=action_id, accepted=True)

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
