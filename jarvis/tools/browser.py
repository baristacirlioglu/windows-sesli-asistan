from __future__ import annotations

import webbrowser
from collections.abc import Callable, Mapping
from typing import Any, ClassVar
from urllib.parse import urlparse

from jarvis.safety.risk import RiskLevel
from jarvis.tools.base import BaseTool
from jarvis.tools.schemas import ToolResult

UrlOpener = Callable[[str], bool]


class BrowserTool(BaseTool):
    name: ClassVar[str] = "browser.open_url"
    description: ClassVar[str] = "Open a validated http or https URL in the default browser."
    risk_level: ClassVar[RiskLevel] = RiskLevel.LOW
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "Absolute URL with http or https scheme.",
            }
        },
        "required": ["url"],
        "additionalProperties": False,
    }

    def __init__(self, opener: UrlOpener | None = None) -> None:
        self._opener = opener or webbrowser.open

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        url = str(args.get("url", "")).strip()
        validation_error = self._validate_url(url)
        if validation_error:
            return ToolResult(
                success=False, message="Invalid URL.", error=validation_error, data={"url": url}
            )

        opened = self._opener(url)
        if not opened:
            return ToolResult(
                success=False,
                message="Browser did not accept the URL.",
                error="webbrowser.open returned False.",
                data={"url": url},
            )

        return ToolResult(success=True, message="URL opened.", data={"url": url})

    @staticmethod
    def _validate_url(url: str) -> str | None:
        if not url:
            return "URL is required."

        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return "Only http and https URLs are allowed."
        if not parsed.netloc:
            return "URL must include a host."
        return None
