from __future__ import annotations

import logging
from argparse import ArgumentParser, Namespace
from collections.abc import Sequence

from atlas.app.config import load_config
from atlas.app.lifecycle import AtlasLifecycle
from atlas.app.logging_config import setup_logging
from atlas.audio.wake_word import (
    WakeWordListener,
    create_wake_word_provider_from_config,
)
from atlas.realtime.client import RealtimeClient
from atlas.realtime.tool_bridge import ToolBridge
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


def build_tool_bridge(registry: ToolRegistry | None = None) -> ToolBridge:
    config = load_config()
    return ToolBridge(
        registry=registry or build_default_registry(),
        safety_policy=SafetyPolicy(confirm_high_risk=config.confirm_high_risk),
        confirmation_manager=ConfirmationManager(),
    )


def build_realtime_client(
    registry: ToolRegistry | None = None,
    tool_bridge: ToolBridge | None = None,
) -> RealtimeClient:
    active_registry = registry or build_default_registry()
    return RealtimeClient(
        config=load_config(),
        registry=active_registry,
        tool_bridge=tool_bridge or build_tool_bridge(active_registry),
    )


def build_wake_word_listener(lifecycle: AtlasLifecycle) -> WakeWordListener:
    config = load_config()
    provider = create_wake_word_provider_from_config(config)
    return WakeWordListener(config=config, provider=provider, lifecycle=lifecycle)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    config = load_config()
    setup_logging(config.log_level)

    lifecycle = AtlasLifecycle()
    provider = create_wake_word_provider_from_config(config)
    wake_word_listener = WakeWordListener(config=config, provider=provider, lifecycle=lifecycle)
    wake_word_listener.start()

    registry = build_default_registry()
    logger.info("atlas_started", extra={"tool_count": len(registry.list_tools())})
    logger.info(
        "wake_word_listening",
        extra={"wake_word": config.wake_word, "provider": config.wake_word_provider},
    )

    if args.mock_trigger:
        run_mock_wake_word_demo(provider, lifecycle)

    if args.connect_realtime:
        realtime_client = build_realtime_client(registry=registry)
        realtime_client.connect(force_real_transport=True)
        realtime_client.close_session()

    wake_word_listener.stop()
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
