from __future__ import annotations

import logging

from jarvis.app.config import load_config
from jarvis.app.lifecycle import JarvisLifecycle
from jarvis.app.logging_config import setup_logging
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


def main() -> int:
    config = load_config()
    setup_logging(config.log_level)

    lifecycle = JarvisLifecycle()
    lifecycle.start_wake_word_listening()

    registry = build_default_registry()
    logger.info("jarvis_started", extra={"tool_count": len(registry.list_tools())})
    logger.info("wake_word_listening", extra={"wake_word": config.wake_word})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
