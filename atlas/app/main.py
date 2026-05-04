from __future__ import annotations

import logging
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
from atlas.realtime.client import RealtimeClient
from atlas.realtime.tool_bridge import ToolBridge
from atlas.safety.audit import AuditLogger, JsonlAuditSink
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.policies import SafetyPolicy
from atlas.tools.app_launcher import AppLauncherTool
from atlas.tools.browser import BrowserTool
from atlas.tools.filesystem import FileSystemTool
from atlas.tools.powershell import PowerShellTool
from atlas.tools.registry import ToolRegistry
from atlas.tools.screen import ScreenTool
from atlas.tools.whatsapp import WhatsAppTool
from atlas.tools.youtube import YouTubeTool

logger = logging.getLogger(__name__)


def build_default_registry() -> ToolRegistry:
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
    return registry


def build_tool_bridge(
    registry: ToolRegistry | None = None,
    config: AtlasConfig | None = None,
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
            audit_logger=audit_logger,
            default_timeout_seconds=active_config.confirmation_timeout_seconds,
        ),
        audit_logger=audit_logger,
    )


def build_realtime_client(
    registry: ToolRegistry | None = None,
    tool_bridge: ToolBridge | None = None,
    config: AtlasConfig | None = None,
) -> RealtimeClient:
    active_registry = registry or build_default_registry()
    active_config = config or load_config()
    return RealtimeClient(
        config=active_config,
        registry=active_registry,
        tool_bridge=tool_bridge or build_tool_bridge(active_registry, config=active_config),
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
) -> tuple[AtlasConversationOrchestrator, object]:
    provider = create_wake_word_provider_from_config(config)
    wake_word_listener = WakeWordListener(config=config, provider=provider, lifecycle=lifecycle)
    tool_bridge = build_tool_bridge(registry=registry, config=config)
    realtime_client = build_realtime_client(
        registry=registry,
        tool_bridge=tool_bridge,
        config=config,
    )
    audio_pipeline = build_audio_pipeline(config, realtime_client)
    return (
        AtlasConversationOrchestrator(
            config=config,
            lifecycle=lifecycle,
            wake_word_listener=wake_word_listener,
            realtime_client=realtime_client,
            audio_pipeline=audio_pipeline,
        ),
        provider,
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    config = load_config()
    setup_logging(config.log_level)

    lifecycle = AtlasLifecycle()
    registry = build_default_registry()
    orchestrator, provider = build_conversation_orchestrator(
        config=config,
        lifecycle=lifecycle,
        registry=registry,
    )
    orchestrator.start()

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

    orchestrator.stop()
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
    return parser.parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(main())
