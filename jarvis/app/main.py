from __future__ import annotations

import logging
from argparse import ArgumentParser, Namespace
from collections.abc import Sequence

from jarvis.app.config import load_config
from jarvis.app.lifecycle import JarvisLifecycle
from jarvis.app.logging_config import setup_logging
from jarvis.audio.wake_word import MockWakeWordProvider, WakeWordListener, create_wake_word_provider
from jarvis.realtime.tool_bridge import ToolBridge
from jarvis.safety.confirmation import ConfirmationManager
from jarvis.safety.policies import SafetyPolicy
from jarvis.tools.app_launcher import AppLauncherTool
from jarvis.tools.browser import BrowserTool
from jarvis.tools.filesystem import FileSystemTool
from jarvis.tools.powershell import PowerShellTool
from jarvis.tools.registry import ToolRegistry
from jarvis.tools.screen import ScreenTool
from jarvis.tools.whatsapp import WhatsAppTool
from jarvis.tools.youtube import YouTubeTool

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


def build_wake_word_listener(lifecycle: JarvisLifecycle) -> WakeWordListener:
    config = load_config()
    provider = create_wake_word_provider(config.wake_word_provider, config.wake_word)
    return WakeWordListener(config=config, provider=provider, lifecycle=lifecycle)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    config = load_config()
    setup_logging(config.log_level)

    lifecycle = JarvisLifecycle()
    provider = create_wake_word_provider(config.wake_word_provider, config.wake_word)
    wake_word_listener = WakeWordListener(config=config, provider=provider, lifecycle=lifecycle)
    wake_word_listener.start()

    registry = build_default_registry()
    logger.info("jarvis_started", extra={"tool_count": len(registry.list_tools())})
    logger.info(
        "wake_word_listening",
        extra={"wake_word": config.wake_word, "provider": config.wake_word_provider},
    )

    if args.mock_trigger:
        run_mock_wake_word_demo(provider, lifecycle)

    wake_word_listener.stop()
    return 0


def run_mock_wake_word_demo(provider: object, lifecycle: JarvisLifecycle) -> None:
    if not isinstance(provider, MockWakeWordProvider):
        logger.warning("mock_wake_word_demo_skipped_non_mock_provider")
        return

    provider.trigger()
    logger.info("mock_wake_word_demo_completed", extra={"state": lifecycle.state})


def _parse_args(argv: Sequence[str] | None) -> Namespace:
    parser = ArgumentParser(description="Jarvis assistant development entrypoint.")
    parser.add_argument(
        "--mock-trigger",
        action="store_true",
        help="Trigger the mock wake word once and log the lifecycle transition.",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(main())
