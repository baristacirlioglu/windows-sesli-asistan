from __future__ import annotations

import webbrowser
from collections.abc import Callable, Mapping
from typing import Any, ClassVar
from urllib.parse import urlencode

from jarvis.safety.risk import RiskLevel
from jarvis.tools.base import BaseTool
from jarvis.tools.schemas import ToolResult

UrlOpener = Callable[[str], bool]


class YouTubeTool(BaseTool):
    name: ClassVar[str] = "youtube.search"
    description: ClassVar[str] = "Open a YouTube search URL for the provided query."
    risk_level: ClassVar[RiskLevel] = RiskLevel.LOW
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search query to open on YouTube.",
            }
        },
        "required": ["query"],
        "additionalProperties": False,
    }

    def __init__(self, opener: UrlOpener | None = None) -> None:
        self._opener = opener or webbrowser.open

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        query = str(args.get("query", "")).strip()
        if not query:
            return ToolResult(
                success=False, message="Search query is required.", error="Missing query."
            )

        url = "https://www.youtube.com/results?" + urlencode({"search_query": query})
        opened = self._opener(url)
        if not opened:
            return ToolResult(
                success=False,
                message="Browser did not accept the YouTube search URL.",
                error="webbrowser.open returned False.",
                data={"url": url},
            )

        return ToolResult(success=True, message="YouTube search opened.", data={"url": url})
