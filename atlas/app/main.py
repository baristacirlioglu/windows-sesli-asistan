from __future__ import annotations

import logging
import threading
import time
from argparse import ArgumentParser, Namespace
from collections.abc import Sequence

from atlas.app.config import AtlasConfig, load_config
from atlas.app.lifecycle import AtlasLifecycle
from atlas.app.logging_config import setup_logging
from atlas.app.orchestration import AtlasConversationOrchestrator
from atlas.audio.microphone import create_microphone_input
from atlas.audio.pipeline import AudioPipeline
from atlas.audio.speaker import create_speaker_output
from atlas.audio.wake_word import (
    WakeWordListener,
    create_wake_word_provider_from_config,
)
from atlas.memory.service import AtlasMemory
from atlas.memory.sqlite_store import SQLiteStore
from atlas.realtime.client import RealtimeClient
from atlas.realtime.tool_bridge import ToolBridge
from atlas.safety.audit import AuditLogger, JsonlAuditSink
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.policies import SafetyPolicy
from atlas.tools.app_launcher import AppLauncherTool
from atlas.tools.browser import BrowserTool
from atlas.tools.filesystem import FileSystemTool
from atlas.tools.memory import MemoryTool
from atlas.tools.powershell import PowerShellTool
from atlas.tools.registry import ToolRegistry
from atlas.tools.screen import ScreenTool
from atlas.tools.whatsapp import WhatsAppTool
from atlas.tools.youtube import YouTubeTool
from atlas.ui.confirmation import ConfirmationUI
from atlas.ui.tray import TrayApp

logger = logging.getLogger(__name__)


def build_memory_service(config: AtlasConfig) -> AtlasMemory:
    return AtlasMemory(
        SQLiteStore(config.memory_path),
        config_enabled=config.memory_enabled,
        record_command_history=config.memory_record_command_history,
        record_conversation_summaries=config.memory_record_conversation_summaries,
    )


def build_default_registry(*, memory: AtlasMemory | None = None) -> ToolRegistry:
    registry = ToolRegistry()
    for tool in (
        AppLauncherTool(),
        BrowserTool(),
        YouTubeTool(),
        WhatsAppTool(),
        FileSystemTool(),
        PowerShellTool(),
        ScreenTool(),
    ):
        registry.register(tool)
    if memory:
        registry.register(MemoryTool(memory))
    return registry


def build_tool_bridge(
    registry: ToolRegistry | None = None,
    config: AtlasConfig | None = None,
    confirmation_ui: ConfirmationUI | None = None,
) -> ToolBridge:
    active_config = config or load_config()
    audit_logger = AuditLogger(
        JsonlAuditSink(active_config.audit_log_path) if active_config.audit_log_path else None
    )
    return ToolBridge(
        registry=registry or build_default_registry(),
        safety_policy=SafetyPolicy(
            confirm_high_risk=active_config.confirm_high_risk,
            high_risk_confirmation_timeout_seconds=active_config.confirmation_timeout_seconds,
        ),
        confirmation_manager=ConfirmationManager(
            ui=confirmation_ui,
            audit_logger=audit_logger,
            default_timeout_seconds=active_config.confirmation_timeout_seconds,
        ),
        audit_logger=audit_logger,
    )


def build_realtime_client(
    registry: ToolRegistry | None = None,
    tool_bridge: ToolBridge | None = None,
    config: AtlasConfig | None = None,
    memory: AtlasMemory | None = None,
    confirmation_ui: ConfirmationUI | None = None,
) -> RealtimeClient:
    active_registry = registry or build_default_registry(memory=memory)
    active_config = config or load_config()
    return RealtimeClient(
        config=active_config,
        registry=active_registry,
        tool_bridge=tool_bridge
        or build_tool_bridge(
            active_registry,
            config=active_config,
            confirmation_ui=confirmation_ui,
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
) -> tuple[AtlasConversationOrchestrator, object]:
    provider = create_wake_word_provider_from_config(config)
    wake_word_listener = WakeWordListener(config=config, provider=provider, lifecycle=lifecycle)
    tool_bridge = build_tool_bridge(
        registry=registry,
        config=config,
        confirmation_ui=confirmation_ui,
    )
    realtime_client = build_realtime_client(
        registry=registry,
        tool_bridge=tool_bridge,
        config=config,
        memory=memory,
        confirmation_ui=confirmation_ui,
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
        ),
        provider,
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    config = load_config()
    setup_logging(config.log_level)

    lifecycle = AtlasLifecycle()
    memory = build_memory_service(config)
    registry = build_default_registry(memory=memory)
    tray_app = TrayApp()
    tray_app.start()
    orchestrator, provider = build_conversation_orchestrator(
        config=config,
        lifecycle=lifecycle,
        registry=registry,
        memory=memory,
        confirmation_ui=tray_app,
    )
    tray_app.bind_lifecycle(
        lifecycle,
        config,
        realtime_connected=lambda: orchestrator.realtime_client.connected,
        wake_word_listening=lambda: orchestrator.wake_word_listener.is_running,
        memory_enabled=lambda: memory.effective_enabled,
        last_error=lambda: orchestrator.last_error,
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
        logger.info(
            "wake_word_listening",
            extra={"wake_word": config.wake_word, "provider": config.wake_word_provider},
        )

        if args.mock_trigger:
            run_mock_wake_word_demo(provider, lifecycle)

        if args.connect_realtime:
            orchestrator.start_active_conversation(force_real_transport=True)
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

    finally:
        orchestrator.stop()
        tray_app.stop()
        memory.close()
    return 0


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
        orchestrator.pump_audio_once()
        orchestrator.handle_next_realtime_event()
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
        default=0.02,
        help="Idle sleep between microphone/event polling iterations during live realtime use.",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(main())
