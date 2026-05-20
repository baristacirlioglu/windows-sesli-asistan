from __future__ import annotations

import logging
import threading
import time
from argparse import ArgumentParser, Namespace
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from atlas.app.config import AtlasConfig, load_config, resolve_user_data_config_paths
from atlas.app.control_plane import normalize_voice_input_mode
from atlas.app.lifecycle import AtlasLifecycle, AtlasState
from atlas.app.logging_config import setup_logging
from atlas.app.orchestration import AtlasConversationOrchestrator
from atlas.app.push_to_talk import PushToTalkController
from atlas.app.telemetry import build_telemetry_store
from atlas.audio.devices import HeadlessAudioDeviceEnumerator, SoundDeviceAudioDeviceEnumerator
from atlas.audio.health import LiveAudioChecklist, build_live_audio_checklist
from atlas.audio.microphone import create_microphone_input
from atlas.audio.pipeline import AudioPipeline
from atlas.audio.speaker import create_speaker_output
from atlas.audio.wake_word import (
    WakeWordListener,
    create_wake_word_provider_from_config,
)
from atlas.memory.service import AtlasMemory
from atlas.memory.sqlite_store import SQLiteStore
from atlas.packaging.paths import env_file_path, is_frozen
from atlas.realtime.client import RealtimeClient
from atlas.realtime.tool_bridge import ToolBridge
from atlas.safety.audit import AuditLogger, JsonlAuditSink
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.policies import SafetyPolicy
from atlas.tools.agentic_action import AgenticActionTool
from atlas.tools.app_launcher import AppLauncherTool
from atlas.tools.browser import BrowserTool
from atlas.tools.controlled_actions import ControlledAppActionTool, ControlledBrowserActionTool
from atlas.tools.desktop_automation import AppDesktopActionTool, DesktopAutomationTool
from atlas.tools.filesystem import FileSystemTool
from atlas.tools.memory import MemoryTool
from atlas.tools.powershell import PowerShellTool
from atlas.tools.registry import ToolRegistry
from atlas.tools.screen import ScreenTool
from atlas.tools.screen_observe import ScreenObserveTool
from atlas.tools.system_control import SystemControlTool
from atlas.tools.ui_inspect import UIInspectTool
from atlas.tools.whatsapp import WhatsAppTool
from atlas.tools.youtube import YouTubeTool
from atlas.ui.assistant import activity_items_from_records
from atlas.ui.confirmation import ConfirmationUI
from atlas.ui.memory import HeadlessMemoryUI
from atlas.ui.settings import HeadlessSettingsUI, SettingsController, SettingsSaveResult
from atlas.ui.shell import (
    DesktopShellBackend,
    DesktopShellUnavailable,
    HeadlessDesktopShellAdapter,
    OptionalWindowsDesktopShellAdapter,
    create_desktop_shell_adapter,
)
from atlas.ui.status import TrayQuickAction
from atlas.ui.tray import TrayApp
from atlas.vision.context import (
    ScreenContextObserver,
    ScreenContextSettings,
    build_screen_context_observer_from_config,
)

logger = logging.getLogger(__name__)


def build_memory_service(config: AtlasConfig) -> AtlasMemory:
    return AtlasMemory(
        SQLiteStore(config.memory_path),
        config_enabled=config.memory_enabled,
        record_command_history=config.memory_record_command_history,
        record_conversation_summaries=config.memory_record_conversation_summaries,
    )


def build_default_registry(
    *,
    config: AtlasConfig | None = None,
    memory: AtlasMemory | None = None,
    memory_ui: HeadlessMemoryUI | None = None,
    screen_context_observer: ScreenContextObserver | None = None,
) -> ToolRegistry:
    registry = ToolRegistry()
    for tool in (
        AppLauncherTool(),
        BrowserTool(),
        ControlledBrowserActionTool(),
        ControlledAppActionTool(),
        SystemControlTool(),
        DesktopAutomationTool(),
        AppDesktopActionTool(),
        YouTubeTool(),
        WhatsAppTool(),
        FileSystemTool(),
        PowerShellTool(),
        ScreenTool(),
        ScreenObserveTool(observer=screen_context_observer, config=config),
        UIInspectTool(observer=screen_context_observer, config=config),
        AgenticActionTool(observer=screen_context_observer, config=config),
    ):
        registry.register(tool)
    if memory:
        registry.register(MemoryTool(memory, ui=memory_ui))
    return registry


def build_tool_bridge(
    registry: ToolRegistry | None = None,
    config: AtlasConfig | None = None,
    confirmation_ui: ConfirmationUI | None = None,
    telemetry: object | None = None,
) -> ToolBridge:
    active_config = config or load_config()
    audit_logger = AuditLogger(
        JsonlAuditSink(active_config.audit_log_path) if active_config.audit_log_path else None
    )
    return ToolBridge(
        registry=registry or build_default_registry(config=active_config),
        safety_policy=SafetyPolicy(
            confirm_high_risk=active_config.confirm_high_risk,
            high_risk_confirmation_timeout_seconds=active_config.confirmation_timeout_seconds,
        ),
        confirmation_manager=ConfirmationManager(
            ui=confirmation_ui,
            audit_logger=audit_logger,
            default_timeout_seconds=active_config.confirmation_timeout_seconds,
            telemetry=telemetry,
        ),
        audit_logger=audit_logger,
    )


def build_realtime_client(
    registry: ToolRegistry | None = None,
    tool_bridge: ToolBridge | None = None,
    config: AtlasConfig | None = None,
    memory: AtlasMemory | None = None,
    confirmation_ui: ConfirmationUI | None = None,
    telemetry: object | None = None,
) -> RealtimeClient:
    active_config = config or load_config()
    active_registry = registry or build_default_registry(config=active_config, memory=memory)
    return RealtimeClient(
        config=active_config,
        registry=active_registry,
        tool_bridge=tool_bridge
        or build_tool_bridge(
            active_registry,
            config=active_config,
            confirmation_ui=confirmation_ui,
            telemetry=telemetry,
        ),
        instructions_provider=memory.build_assistant_instructions if memory else None,
    )


def build_wake_word_listener(
    lifecycle: AtlasLifecycle,
    config: AtlasConfig | None = None,
) -> WakeWordListener:
    active_config = config or load_config()
    provider = create_wake_word_provider_from_config(active_config)
    return WakeWordListener(config=active_config, provider=provider, lifecycle=lifecycle)


def build_audio_pipeline(config: AtlasConfig, realtime_client: RealtimeClient) -> AudioPipeline:
    return AudioPipeline(
        microphone=create_microphone_input(config),
        speaker=create_speaker_output(config),
        realtime_sink=realtime_client,
        sample_rate=config.audio_sample_rate,
        channels=config.audio_channels,
        sample_width=config.audio_sample_width,
    )


def build_conversation_orchestrator(
    *,
    config: AtlasConfig,
    lifecycle: AtlasLifecycle,
    registry: ToolRegistry,
    memory: AtlasMemory | None = None,
    confirmation_ui: ConfirmationUI | None = None,
    tool_bridge: ToolBridge | None = None,
    telemetry: object | None = None,
) -> tuple[AtlasConversationOrchestrator, object]:
    provider = create_wake_word_provider_from_config(config)
    wake_word_listener = WakeWordListener(config=config, provider=provider, lifecycle=lifecycle)
    active_tool_bridge = tool_bridge or build_tool_bridge(
        registry=registry,
        config=config,
        confirmation_ui=confirmation_ui,
    )
    realtime_client = build_realtime_client(
        registry=registry,
        tool_bridge=active_tool_bridge,
        config=config,
        memory=memory,
        confirmation_ui=confirmation_ui,
        telemetry=telemetry,
    )
    audio_pipeline = build_audio_pipeline(config, realtime_client)
    return (
        AtlasConversationOrchestrator(
            config=config,
            lifecycle=lifecycle,
            wake_word_listener=wake_word_listener,
            realtime_client=realtime_client,
            audio_pipeline=audio_pipeline,
            memory=memory,
            telemetry=telemetry,
        ),
        provider,
    )


def build_desktop_shell_adapter(
    config: AtlasConfig,
    *,
    backend: str | None = None,
    fallback_to_headless: bool | None = None,
) -> object:
    requested_backend = _normalize_desktop_shell_backend(backend or config.desktop_shell_backend)
    should_fallback = (
        config.desktop_shell_fallback_to_headless
        if fallback_to_headless is None
        else fallback_to_headless
    )
    try:
        adapter = create_desktop_shell_adapter(requested_backend)
    except (ValueError, DesktopShellUnavailable) as exc:
        if not should_fallback:
            raise DesktopShellUnavailable(str(exc)) from exc
        logger.warning(
            "desktop_shell_backend_fell_back_to_headless",
            extra={"backend": str(backend or config.desktop_shell_backend), "error": str(exc)},
        )
        return HeadlessDesktopShellAdapter()

    missing_modules = getattr(adapter, "missing_modules", ())
    if missing_modules:
        message = "Desktop shell libraries are not installed: " + ", ".join(
            str(module) for module in missing_modules
        )
        if not should_fallback:
            raise DesktopShellUnavailable(message)
        logger.warning(
            "desktop_shell_dependency_missing_fell_back_to_headless",
            extra={"backend": requested_backend, "missing_modules": tuple(missing_modules)},
        )
        return HeadlessDesktopShellAdapter()
    if requested_backend == DesktopShellBackend.PYSTRAY_PYWEBVIEW.value and isinstance(
        adapter, OptionalWindowsDesktopShellAdapter
    ):
        adapter.defer_webview_start = config.assistant_window_on_start
        if config.assistant_window_on_start:
            adapter.start_webview_threaded = False
    return adapter


def build_tray_app(
    config: AtlasConfig,
    *,
    shell_backend: str | None = None,
    fallback_to_headless: bool | None = None,
) -> TrayApp:
    shell_adapter = build_desktop_shell_adapter(
        config,
        backend=shell_backend,
        fallback_to_headless=fallback_to_headless,
    )
    settings_ui = HeadlessSettingsUI()
    settings_controller = SettingsController(
        config,
        ui=settings_ui,
        device_enumerator=(
            SoundDeviceAudioDeviceEnumerator()
            if isinstance(shell_adapter, OptionalWindowsDesktopShellAdapter)
            else HeadlessAudioDeviceEnumerator()
        ),
    )
    return TrayApp(
        settings_ui=settings_ui,
        settings_controller=settings_controller,
        shell_adapter=shell_adapter,
    )


def start_tray_app(
    tray_app: TrayApp,
    config: AtlasConfig,
    *,
    shell_backend: str | None = None,
    fallback_to_headless: bool | None = None,
) -> TrayApp:
    try:
        tray_app.start()
        return tray_app
    except DesktopShellUnavailable as exc:
        should_fallback = (
            config.desktop_shell_fallback_to_headless
            if fallback_to_headless is None
            else fallback_to_headless
        )
        if not should_fallback:
            raise
        logger.warning(
            "desktop_shell_start_failed_fell_back_to_headless",
            extra={"backend": shell_backend or config.desktop_shell_backend, "error": str(exc)},
        )
        fallback_tray = build_tray_app(config, shell_backend=DesktopShellBackend.HEADLESS.value)
        fallback_tray.start()
        return fallback_tray


def _bind_tray_runtime_actions(
    tray_app: TrayApp,
    *,
    config: AtlasConfig,
    orchestrator: AtlasConversationOrchestrator,
    tool_bridge: ToolBridge,
    screen_context_observer: ScreenContextObserver | None = None,
    config_provider: Callable[[], AtlasConfig] | None = None,
    push_to_talk_state: Callable[[], str] | None = None,
) -> None:
    binder = getattr(tray_app.shell_adapter, "bind_quick_action_handler", None)
    if not callable(binder):
        return

    def active_config() -> AtlasConfig:
        return config_provider() if config_provider else config

    def sync_runtime_status() -> None:
        current_config = active_config()
        tray_app.sync_from_runtime(
            state=orchestrator.lifecycle.state,
            config=current_config,
            realtime_connected=orchestrator.realtime_client.connected,
            wake_word_listening=orchestrator.wake_word_listener.is_running,
            push_to_talk_state=push_to_talk_state() if push_to_talk_state else "idle",
            last_error=orchestrator.last_error,
            realtime_latency=orchestrator.latency_snapshot,
            screen_context_paused=(
                screen_context_observer.paused if screen_context_observer else False
            ),
        )

    def dispatch(action_id: str) -> object:
        if action_id == TrayQuickAction.OPEN_ASSISTANT.value:
            event = tray_app.trigger_quick_action(action_id)
            if event.accepted:
                tray_app.show_assistant_window(
                    activity_items=activity_items_from_records(orchestrator.history)
                )
            return event

        event = tray_app.handle_quick_action(
            action_id,
            config=active_config(),
            confirmation_manager=tool_bridge.confirmation_manager,
            on_shutdown_confirmed=orchestrator.shutdown,
        )
        if not event.accepted:
            return event
        if action_id == TrayQuickAction.PAUSE_SCREEN_CONTEXT.value:
            if screen_context_observer is not None:
                screen_context_observer.pause()
            sync_runtime_status()
        elif action_id == TrayQuickAction.RESUME_SCREEN_CONTEXT.value:
            if screen_context_observer is not None:
                screen_context_observer.resume()
            sync_runtime_status()
        elif action_id == TrayQuickAction.SLEEP.value:
            orchestrator.enter_sleep_mode()
        elif action_id == TrayQuickAction.WAKE.value:
            orchestrator.start()
        elif action_id == TrayQuickAction.SHUTDOWN.value:
            logger.info(
                "tray_shutdown_quick_action_pending_confirmation",
                extra={"pending_confirmation_id": event.pending_confirmation_id},
            )
        return event

    binder(dispatch)


def _bind_assistant_runtime_actions(
    tray_app: TrayApp,
    *,
    config: AtlasConfig,
    orchestrator: AtlasConversationOrchestrator,
    push_to_talk_controller: PushToTalkController,
    config_provider: Callable[[], AtlasConfig] | None = None,
    screen_context_observer: ScreenContextObserver | None = None,
) -> None:
    def active_config() -> AtlasConfig:
        return config_provider() if config_provider else config

    def sync_assistant_status() -> None:
        current_config = active_config()
        tray_app.sync_from_runtime(
            state=orchestrator.lifecycle.state,
            config=current_config,
            realtime_connected=orchestrator.realtime_client.connected,
            wake_word_listening=orchestrator.wake_word_listener.is_running,
            push_to_talk_state=push_to_talk_controller.state.value,
            last_error=orchestrator.last_error,
            realtime_latency=orchestrator.latency_snapshot,
            screen_context_paused=(
                screen_context_observer.paused if screen_context_observer else False
            ),
        )

    set_ptt_state_listener = getattr(push_to_talk_controller, "set_state_listener", None)
    if callable(set_ptt_state_listener):
        set_ptt_state_listener(lambda _state: sync_assistant_status())

    def handle_ptt_down() -> object:
        result = push_to_talk_controller.handle_button_down()
        sync_assistant_status()
        return result

    def handle_ptt_up() -> object:
        result = push_to_talk_controller.handle_button_up()
        sync_assistant_status()
        return result

    def handle_ptt_cancel() -> object:
        result = push_to_talk_controller.cancel()
        sync_assistant_status()
        return result

    tray_app.bind_assistant_push_to_talk_handlers(
        on_down=handle_ptt_down,
        on_up=handle_ptt_up,
        on_cancel=handle_ptt_cancel,
    )

    def pause_screen_context() -> dict[str, object]:
        current_config = active_config()
        if screen_context_observer is None:
            return {
                "success": False,
                "message": "Screen context runtime is not configured.",
            }
        screen_context_observer.pause()
        sync_assistant_status()
        return {
            "success": True,
            "message": "Screen context paused.",
            "screen_context_enabled": current_config.screen_context_enabled,
            "screen_context_state": "paused" if current_config.screen_context_enabled else "off",
        }

    def resume_screen_context() -> dict[str, object]:
        current_config = active_config()
        if screen_context_observer is None:
            return {
                "success": False,
                "message": "Screen context runtime is not configured.",
            }
        screen_context_observer.resume()
        sync_assistant_status()
        return {
            "success": True,
            "message": "Screen context resumed."
            if current_config.screen_context_enabled
            else "Screen context is disabled in settings.",
            "screen_context_enabled": current_config.screen_context_enabled,
            "screen_context_state": "on" if current_config.screen_context_enabled else "off",
        }

    tray_app.bind_assistant_screen_context_handlers(
        on_pause=pause_screen_context,
        on_resume=resume_screen_context,
    )

    def retry_recovery() -> dict[str, object]:
        current_config = active_config()
        if orchestrator.realtime_client.connected:
            success = True
            message = "Realtime is already connected."
        elif _assistant_retry_can_preconnect(current_config):
            success = orchestrator.preconnect_realtime()
            message = "Realtime recovery started." if success else "Realtime recovery failed."
            if not success:
                orchestrator.start()
        else:
            success = orchestrator.start()
            mode = normalize_voice_input_mode(current_config.voice_input_mode)
            if mode == "wake_word":
                message = (
                    "Wake listening restarted."
                    if success
                    else "Wake listening could not be restarted."
                )
            elif mode in {"push_to_talk_hold", "push_to_talk_toggle"}:
                message = "Push-to-talk is ready." if success else "Push-to-talk recovery failed."
            else:
                message = "Assistant recovery refreshed." if success else "Recovery failed."

        if success:
            orchestrator.last_error = None
        sync_assistant_status()
        return {
            "success": success,
            "message": message,
            "connected": orchestrator.realtime_client.connected,
            "last_error": orchestrator.last_error,
        }

    tray_app.bind_assistant_retry_handler(retry_recovery)


def _assistant_retry_can_preconnect(config: AtlasConfig) -> bool:
    return (
        normalize_voice_input_mode(config.voice_input_mode) == "manual"
        and config.realtime_preconnect
        and config.realtime_enabled
        and not config.realtime_mock_mode
        and bool(config.openai_api_key)
    )


def _runtime_config_from_settings_result(
    config: AtlasConfig,
    result: SettingsSaveResult,
) -> AtlasConfig:
    if not result.success:
        return config

    updates: dict[str, object] = {}
    saved_fields = set(result.saved_fields)
    if {"model", "model_preset"} & saved_fields:
        updates["model"] = result.view.model
        updates["model_preset"] = result.view.model_preset
    if "voice_input_mode" in saved_fields:
        updates["voice_input_mode"] = result.view.voice_input_mode
        updates["push_to_talk_toggle"] = result.view.push_to_talk_toggle

    for field_name in saved_fields - {"model", "model_preset", "voice_input_mode"}:
        if hasattr(config, field_name) and hasattr(result.view, field_name):
            updates[field_name] = getattr(result.view, field_name)

    return replace(config, **updates) if updates else config


def _apply_voice_input_mode_runtime_transition(
    *,
    old_mode: str,
    new_mode: str,
    orchestrator: AtlasConversationOrchestrator,
    push_to_talk_controller: PushToTalkController,
) -> None:
    old_ptt = old_mode in {"push_to_talk_hold", "push_to_talk_toggle"}
    new_ptt = new_mode in {"push_to_talk_hold", "push_to_talk_toggle"}
    if old_ptt or push_to_talk_controller.state.value != "idle":
        push_to_talk_controller.cancel()

    if old_mode == "wake_word" and orchestrator.active_input_source == "wake_word":
        orchestrator.close_active_session()
        orchestrator.lifecycle.finish_active_session(next_state=AtlasState.IDLE)

    if new_mode == "wake_word":
        orchestrator.start()
        return

    if orchestrator.wake_word_listener.is_running:
        orchestrator.wake_word_listener.stop()
    if orchestrator.lifecycle.state is AtlasState.LISTENING:
        orchestrator.lifecycle.return_to_idle()
    if not new_ptt and orchestrator.active_input_source == "push_to_talk":
        push_to_talk_controller.cancel()


def _bind_confirmation_runtime_actions(
    tray_app: TrayApp,
    tool_bridge: ToolBridge,
) -> None:
    def dispatch(decision: str, action_id: str) -> object:
        if tray_app.has_pending_quick_action(action_id):
            if decision == "approve":
                return tray_app.confirm_quick_action(
                    action_id,
                    tool_bridge.confirmation_manager,
                )
            return tray_app.cancel_quick_action(
                action_id,
                tool_bridge.confirmation_manager,
            )
        if decision == "approve":
            return tool_bridge.confirm_pending(action_id)
        return tool_bridge.cancel_pending(action_id)

    tray_app.bind_confirmation_action_handler(dispatch)


def _normalize_desktop_shell_backend(value: str) -> str:
    normalized = value.strip().casefold()
    aliases = {
        "desktop": DesktopShellBackend.PYSTRAY_PYWEBVIEW.value,
        "windows": DesktopShellBackend.PYSTRAY_PYWEBVIEW.value,
        "real": DesktopShellBackend.PYSTRAY_PYWEBVIEW.value,
        "pywebview": DesktopShellBackend.PYSTRAY_PYWEBVIEW.value,
        "pystray": DesktopShellBackend.PYSTRAY_PYWEBVIEW.value,
    }
    return aliases.get(normalized, normalized)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)

    # Release smoke test — runs before full bootstrap and exits.
    if args.release_smoke:
        from atlas.packaging.smoke import run_release_smoke

        return run_release_smoke()

    # Use bundle-aware .env path when running frozen.
    env_path = env_file_path() if is_frozen() else None
    config = resolve_user_data_config_paths(
        load_config(env_file=env_path),
        base_dir=env_path.parent if env_path else None,
    )
    runtime_config = config

    if args.release_readiness:
        from atlas.packaging.readiness import run_release_readiness

        return run_release_readiness(config)

    telemetry = build_telemetry_store(config)
    setup_logging(config.log_level, log_path=config.log_path, telemetry=telemetry)

    if args.live_audio_check:
        return run_live_audio_check(
            config,
            start_streams=args.live_audio_check_start_streams,
        )

    lifecycle = AtlasLifecycle()
    memory = build_memory_service(config)
    shell_fallback_override = False if args.no_shell_fallback else None
    try:
        tray_app = build_tray_app(
            config,
            shell_backend=args.shell_backend,
            fallback_to_headless=shell_fallback_override,
        )
        tray_app = start_tray_app(
            tray_app,
            config,
            shell_backend=args.shell_backend,
            fallback_to_headless=shell_fallback_override,
        )
    except DesktopShellUnavailable as exc:
        logger.error("desktop_shell_unavailable", extra={"error": str(exc)})
        print(f"Atlas desktop shell unavailable: {exc}", flush=True)
        memory.close()
        return 1

    screen_context_observer = build_screen_context_observer_from_config(config)
    registry = build_default_registry(
        config=config,
        memory=memory,
        memory_ui=tray_app.memory_ui,
        screen_context_observer=screen_context_observer,
    )
    tool_bridge = build_tool_bridge(
        registry=registry,
        config=config,
        confirmation_ui=tray_app,
        telemetry=telemetry,
    )
    _bind_confirmation_runtime_actions(tray_app, tool_bridge)
    tray_app.bind_memory_action_handler(
        lambda action_id, payload: tool_bridge.handle_tool_call(
            {"name": "memory.manage", "arguments": {**payload, "action": action_id}}
        )
    )
    orchestrator, provider = build_conversation_orchestrator(
        config=config,
        lifecycle=lifecycle,
        registry=registry,
        memory=memory,
        confirmation_ui=tray_app,
        tool_bridge=tool_bridge,
        telemetry=telemetry,
    )
    push_to_talk_controller = PushToTalkController(
        config=config,
        orchestrator=orchestrator,
    )

    def current_config() -> AtlasConfig:
        return runtime_config

    def handle_settings_saved(result: SettingsSaveResult) -> None:
        nonlocal runtime_config
        previous_config = runtime_config
        next_config = _runtime_config_from_settings_result(previous_config, result)
        previous_mode = normalize_voice_input_mode(previous_config.voice_input_mode)
        next_mode = normalize_voice_input_mode(next_config.voice_input_mode)
        runtime_config = next_config
        orchestrator.config = next_config
        orchestrator.realtime_client.config = next_config
        orchestrator.wake_word_listener.config = next_config
        push_to_talk_controller.config = next_config
        screen_context_observer.settings = ScreenContextSettings.from_config(next_config)
        if tray_app.settings_controller is not None:
            tray_app.settings_controller.config = next_config
        if previous_mode != next_mode:
            _apply_voice_input_mode_runtime_transition(
                old_mode=previous_mode,
                new_mode=next_mode,
                orchestrator=orchestrator,
                push_to_talk_controller=push_to_talk_controller,
            )
        tray_app.sync_from_runtime(
            state=orchestrator.lifecycle.state,
            config=next_config,
            realtime_connected=orchestrator.realtime_client.connected,
            wake_word_listening=orchestrator.wake_word_listener.is_running,
            push_to_talk_state=push_to_talk_controller.state.value,
            memory_enabled=memory.effective_enabled,
            last_error=orchestrator.last_error,
            realtime_latency=orchestrator.latency_snapshot,
            screen_context_paused=screen_context_observer.paused,
        )

    tray_app.add_settings_saved_listener(handle_settings_saved)
    _bind_tray_runtime_actions(
        tray_app,
        config=config,
        orchestrator=orchestrator,
        tool_bridge=tool_bridge,
        screen_context_observer=screen_context_observer,
        config_provider=current_config,
        push_to_talk_state=lambda: push_to_talk_controller.state.value,
    )
    _bind_assistant_runtime_actions(
        tray_app,
        config=config,
        orchestrator=orchestrator,
        push_to_talk_controller=push_to_talk_controller,
        config_provider=current_config,
        screen_context_observer=screen_context_observer,
    )
    tray_app.bind_lifecycle(
        lifecycle,
        config,
        config_provider=current_config,
        realtime_connected=lambda: orchestrator.realtime_client.connected,
        wake_word_listening=lambda: orchestrator.wake_word_listener.is_running,
        push_to_talk_state=lambda: push_to_talk_controller.state.value,
        memory_enabled=lambda: memory.effective_enabled,
        last_error=lambda: orchestrator.last_error,
        realtime_latency=lambda: orchestrator.latency_snapshot,
        screen_context_paused=lambda: screen_context_observer.paused,
    )
    try:
        live_wake_word_detected = threading.Event()
        if args.live_wake_word:
            orchestrator.wake_word_listener.add_callback(
                lambda event: live_wake_word_detected.set()
            )

        started = orchestrator.start()
        if args.live_wake_word and not started:
            logger.error("live_wake_word_demo_failed_to_start")
            print("Atlas live wake word test could not start.", flush=True)
            return 1

        logger.info("atlas_started", extra={"tool_count": len(registry.list_tools())})
        active_wake_provider = _active_wake_provider_name(orchestrator)
        logger.info(
            "wake_word_listening",
            extra={
                "wake_word": config.wake_word,
                "provider": active_wake_provider,
                "configured_provider": config.wake_word_provider,
            },
        )

        if (
            config.assistant_window_on_start
            and tray_app.shell_adapter.backend_id != DesktopShellBackend.HEADLESS.value
        ):
            tray_app.show_assistant_window(
                activity_items=activity_items_from_records(orchestrator.history)
            )

        if _should_preconnect_realtime(args, config):
            orchestrator.preconnect_realtime()

        if args.mock_trigger:
            run_mock_wake_word_demo(provider, lifecycle)

        if args.connect_realtime:
            orchestrator.start_active_conversation(force_real_transport=True)
            orchestrator.close_active_session()

        if args.live_realtime_now:
            started_conversation = orchestrator.start_active_conversation(
                force_real_transport=True,
                input_source="manual",
            )
            if not started_conversation:
                print(
                    "Atlas live realtime conversation could not start. "
                    "Check API, audio and atlas.log.",
                    flush=True,
                )
                return 1
            run_live_realtime_conversation(
                orchestrator,
                idle_sleep_seconds=args.live_realtime_idle_sleep_seconds,
                max_duration_seconds=args.live_realtime_max_duration_seconds,
            )
            orchestrator.close_active_session()

        if args.live_wake_word:
            detected = run_live_wake_word_demo(
                live_wake_word_detected,
                timeout_seconds=args.live_wake_word_timeout_seconds,
            )
            if detected:
                run_live_realtime_conversation(
                    orchestrator,
                    idle_sleep_seconds=args.live_realtime_idle_sleep_seconds,
                    max_duration_seconds=args.live_realtime_max_duration_seconds,
                )

        if _should_run_until_shutdown(args):
            if not started:
                logger.error("atlas_runtime_start_failed_wake_word_listener")
                print(
                    "Atlas could not start wake word listening. Check atlas.log for details.",
                    flush=True,
                )
                return 1
            print_runtime_startup_messages(
                config,
                env_file=env_path or Path.cwd() / ".env",
                active_wake_provider=active_wake_provider,
            )
            print("Atlas is running. Press Ctrl+C to stop.", flush=True)
            run_webview_event_loop = getattr(tray_app.shell_adapter, "run_webview_event_loop", None)
            if (
                config.assistant_window_on_start
                and tray_app.shell_adapter.backend_id != DesktopShellBackend.HEADLESS.value
                and callable(run_webview_event_loop)
            ):
                runtime_thread = threading.Thread(
                    target=run_runtime_loop,
                    args=(orchestrator, lifecycle),
                    kwargs={"idle_sleep_seconds": args.runtime_idle_sleep_seconds},
                    daemon=True,
                )
                runtime_thread.start()
                try:
                    run_webview_event_loop()
                finally:
                    lifecycle.shutdown()
                    runtime_thread.join(timeout=2.0)
            else:
                run_runtime_loop(
                    orchestrator,
                    lifecycle,
                    idle_sleep_seconds=args.runtime_idle_sleep_seconds,
                )

    finally:
        push_to_talk_controller.stop()
        push_to_talk_controller.close()
        orchestrator.stop()
        tray_app.stop()
        memory.close()
    return 0


def _should_run_until_shutdown(args: Namespace) -> bool:
    return not (
        args.mock_trigger or args.connect_realtime or args.live_wake_word or args.live_realtime_now
    )


def _active_wake_provider_name(orchestrator: AtlasConversationOrchestrator) -> str:
    provider_name = getattr(orchestrator.wake_word_listener.provider, "provider_name", None)
    return str(provider_name or orchestrator.config.wake_word_provider)


def runtime_startup_messages(
    config: AtlasConfig,
    *,
    env_file: str | Path | None = None,
    active_wake_provider: str | None = None,
) -> tuple[str, ...]:
    env_hint = str(env_file) if env_file else ".env"
    messages: list[str] = []
    configured_wake_provider = config.wake_word_provider.strip().casefold()
    active_wake_provider_name = (
        (active_wake_provider or configured_wake_provider).strip().casefold()
    )

    if not config.openai_api_key:
        messages.append(f"No OPENAI_API_KEY found. Add it to {env_hint} or set ATLAS_ENV_FILE.")
    if not config.realtime_enabled or config.realtime_mock_mode:
        messages.append(
            "Realtime is in safe/mock mode. Set ATLAS_REALTIME_ENABLED=true and "
            "ATLAS_REALTIME_MOCK_MODE=false for live voice."
        )
    if configured_wake_provider != "mock" and active_wake_provider_name == "mock":
        messages.append(
            f"Wake word provider {config.wake_word_provider} fell back to mock, so "
            "Atlas will not hear real wake words. Install that provider, use Vosk/"
            "openWakeWord, or run --live-realtime-now to test voice without wake word."
        )
    elif configured_wake_provider == "mock":
        messages.append(
            "Wake word provider is mock, so it does not listen to your microphone. "
            "Use windows_speech, vosk or openwakeword for real wake-word QA."
        )
    if config.audio_fake_mode:
        messages.append(
            "Audio fake mode is on. Set ATLAS_AUDIO_FAKE_MODE=false for real "
            "microphone and speaker use."
        )
    return tuple(messages)


def print_runtime_startup_messages(
    config: AtlasConfig,
    *,
    env_file: str | Path | None = None,
    active_wake_provider: str | None = None,
) -> None:
    messages = runtime_startup_messages(
        config,
        env_file=env_file,
        active_wake_provider=active_wake_provider,
    )
    if not messages:
        return
    print("Atlas startup mode:", flush=True)
    for message in messages:
        print(f"  - {message}", flush=True)


def _should_preconnect_realtime(args: Namespace, config: AtlasConfig) -> bool:
    return (
        _should_run_until_shutdown(args)
        and config.realtime_preconnect
        and normalize_voice_input_mode(config.voice_input_mode) == "manual"
        and config.realtime_enabled
        and not config.realtime_mock_mode
        and bool(config.openai_api_key)
    )


def pump_realtime_io_once(
    orchestrator: AtlasConversationOrchestrator,
    *,
    max_audio_frames: int = 50,
    max_events: int = 50,
) -> bool:
    did_work = False

    for _ in range(max(1, max_audio_frames)):
        if not orchestrator.pump_audio_once():
            break
        did_work = True

    for _ in range(max(1, max_events)):
        event = orchestrator.handle_next_realtime_event()
        if event is None:
            break
        did_work = True

    return did_work


def run_runtime_loop(
    orchestrator: AtlasConversationOrchestrator,
    lifecycle: AtlasLifecycle,
    *,
    idle_sleep_seconds: float = 0.005,
) -> None:
    logger.info("atlas_runtime_loop_started")
    try:
        while lifecycle.state is not AtlasState.SHUTTING_DOWN:
            did_work = False
            if orchestrator.realtime_client.connected:
                did_work = pump_realtime_io_once(orchestrator)
            expire_idle_session = getattr(orchestrator, "expire_idle_active_session", None)
            if callable(expire_idle_session):
                did_work = bool(expire_idle_session()) or did_work
            if not did_work:
                time.sleep(max(0.001, idle_sleep_seconds))
    except KeyboardInterrupt:
        logger.info("atlas_runtime_loop_interrupted")
        lifecycle.shutdown()
    finally:
        logger.info("atlas_runtime_loop_stopped", extra={"state": lifecycle.state})


def run_mock_wake_word_demo(provider: object, lifecycle: AtlasLifecycle) -> None:
    trigger = getattr(provider, "trigger", None)
    if not callable(trigger):
        logger.warning("mock_wake_word_demo_skipped_non_triggerable_provider")
        return

    event = trigger()
    if event is None:
        logger.warning("mock_wake_word_demo_skipped_provider_did_not_emit")
        return

    logger.info("mock_wake_word_demo_completed", extra={"state": lifecycle.state})


def run_live_audio_check(
    config: AtlasConfig,
    *,
    start_streams: bool = False,
) -> int:
    checklist = build_live_audio_checklist(config, check_streams=start_streams)
    _print_live_audio_checklist(checklist)
    return 1 if checklist.has_failures else 0


def _print_live_audio_checklist(checklist: LiveAudioChecklist) -> None:
    print(f"Atlas live audio checklist: {checklist.summary_label}", flush=True)
    print(f"Format: {checklist.format_label}", flush=True)
    print(
        "Devices: "
        f"input={checklist.input_device or 'System default input'}, "
        f"output={checklist.output_device or 'System default output'}",
        flush=True,
    )
    print(
        "Buffers: "
        f"input={checklist.buffer_frames} frames, "
        f"speaker_jitter={checklist.output_jitter_buffer_ms} ms",
        flush=True,
    )
    for check in checklist.checks:
        print(
            f"[{check.status.value.upper()}] {check.label}: {check.user_message}",
            flush=True,
        )
        if check.technical_detail:
            print(f"  detail: {check.technical_detail}", flush=True)


def run_live_wake_word_demo(
    detected: threading.Event,
    *,
    timeout_seconds: float,
) -> bool:
    logger.info(
        "live_wake_word_demo_ready",
        extra={"timeout_seconds": timeout_seconds},
    )
    print("Atlas live wake word test is listening. Say: hey atlas", flush=True)
    if detected.wait(timeout=max(1.0, timeout_seconds)):
        logger.info("live_wake_word_demo_detected")
        print("Atlas detected: hey atlas", flush=True)
        return True

    logger.warning("live_wake_word_demo_timed_out")
    print("Atlas live wake word test timed out without detection.", flush=True)
    return False


def run_live_realtime_conversation(
    orchestrator: AtlasConversationOrchestrator,
    *,
    idle_sleep_seconds: float,
    max_duration_seconds: float,
) -> None:
    bootstrap_deadline = time.monotonic() + 5.0
    while (
        time.monotonic() < bootstrap_deadline
        and not orchestrator.realtime_client.connected
        and not orchestrator.last_error
    ):
        time.sleep(0.01)

    if not orchestrator.realtime_client.connected:
        logger.warning(
            "live_realtime_conversation_skipped_not_connected",
            extra={"last_error": orchestrator.last_error},
        )
        return

    print(
        "Realtime conversation is active. Speak naturally to Atlas. Press Ctrl+C to stop.",
        flush=True,
    )
    deadline = time.monotonic() + max(1.0, max_duration_seconds)
    while time.monotonic() < deadline:
        if not orchestrator.realtime_client.connected:
            break
        if not pump_realtime_io_once(orchestrator):
            time.sleep(max(0.001, idle_sleep_seconds))

    logger.info(
        "live_realtime_conversation_finished",
        extra={"connected": orchestrator.realtime_client.connected},
    )


def _parse_args(argv: Sequence[str] | None) -> Namespace:
    parser = ArgumentParser(description="Atlas assistant development entrypoint.")
    parser.add_argument(
        "--mock-trigger",
        action="store_true",
        help="Trigger the mock wake word once and log the lifecycle transition.",
    )
    parser.add_argument(
        "--connect-realtime",
        action="store_true",
        help="Try one realtime WebSocket bootstrap when OPENAI_API_KEY is available.",
    )
    parser.add_argument(
        "--live-wake-word",
        action="store_true",
        help="Listen on the real microphone for one wake word event before exiting.",
    )
    parser.add_argument(
        "--live-realtime-now",
        action="store_true",
        help="Start a bounded live Realtime voice conversation immediately, without wake word.",
    )
    parser.add_argument(
        "--live-audio-check",
        action="store_true",
        help="Print the live audio checklist and exit without OpenAI network access.",
    )
    parser.add_argument(
        "--live-audio-check-start-streams",
        action="store_true",
        help="During --live-audio-check, start microphone and speaker streams once.",
    )
    parser.add_argument(
        "--live-wake-word-timeout-seconds",
        type=float,
        default=120.0,
        help="How long --live-wake-word should wait for a real wake word.",
    )
    parser.add_argument(
        "--live-realtime-max-duration-seconds",
        type=float,
        default=180.0,
        help="How long to keep the live realtime conversation loop active after wake word.",
    )
    parser.add_argument(
        "--live-realtime-idle-sleep-seconds",
        type=float,
        default=0.005,
        help="Idle sleep between microphone/event polling iterations during live realtime use.",
    )
    parser.add_argument(
        "--runtime-idle-sleep-seconds",
        type=float,
        default=0.005,
        help="Idle sleep between runtime loop iterations during normal assistant mode.",
    )
    parser.add_argument(
        "--shell-backend",
        choices=[DesktopShellBackend.HEADLESS.value, DesktopShellBackend.PYSTRAY_PYWEBVIEW.value],
        default=None,
        help="Select the UI shell backend for this run.",
    )
    parser.add_argument(
        "--no-shell-fallback",
        action="store_true",
        help="Return an explicit error if the requested desktop shell cannot start.",
    )
    parser.add_argument(
        "--release-smoke",
        action="store_true",
        help="Run headless release smoke test and exit with code 0 (pass) or 2 (fail).",
    )
    parser.add_argument(
        "--release-readiness",
        action="store_true",
        help="Run fake-first release candidate readiness checks and print manual QA gates.",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(main())
