from __future__ import annotations

import re
import webbrowser
from collections.abc import Callable, Mapping
from typing import Any, ClassVar
from urllib.parse import parse_qs, urlencode, urlsplit

from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult

UrlOpener = Callable[[str], bool]
VIDEO_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{11}$")
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}


class YouTubeTool(BaseTool):
    name: ClassVar[str] = "youtube.search"
    description: ClassVar[str] = (
        "Open safe YouTube search or video URLs in the default browser. Use this for "
        "Turkish commands like 'YouTube'da ara', 'sarki ac', or 'video oynat'."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.LOW
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["search", "play_video"],
                "description": (
                    "search opens a YouTube results URL. play_video opens a watch URL "
                    "only when a valid YouTube video id or URL is provided."
                ),
                "default": "search",
            },
            "query": {
                "type": "string",
                "description": "Search query to open on YouTube.",
            },
            "video_id": {
                "type": "string",
                "description": "11-character YouTube video id for play_video.",
            },
            "url": {
                "type": "string",
                "description": "YouTube watch, shorts, embed, or youtu.be URL for play_video.",
            },
        },
        "required": [],
        "additionalProperties": False,
    }

    def __init__(self, opener: UrlOpener | None = None) -> None:
        self._opener = opener or webbrowser.open_new_tab

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        action = str(args.get("action", "search")).strip().casefold() or "search"
        if action == "search":
            return self._open_search(args)
        if action == "play_video":
            return self._open_video(args)

        return ToolResult(
            success=False,
            message="Unsupported YouTube action.",
            error=f"Unsupported action: {action}",
            data={
                "tool_name": self.name,
                "action": action,
                "opened": False,
                "allowed_actions": ["search", "play_video"],
            },
        )

    def _open_search(self, args: Mapping[str, Any]) -> ToolResult:
        query = str(args.get("query", "")).strip()
        if not query:
            return ToolResult(
                success=False,
                message="Search query is required.",
                error="Missing query.",
                data={"tool_name": self.name, "action": "search", "opened": False},
            )
        if len(query) > 200:
            return ToolResult(
                success=False,
                message="Search query is too long.",
                error="YouTube search query is limited to 200 characters.",
                data={
                    "tool_name": self.name,
                    "action": "search",
                    "query_length": len(query),
                    "opened": False,
                },
            )

        url = "https://www.youtube.com/results?" + urlencode({"search_query": query})
        return self._open_url(
            url=url,
            action="search",
            success_message="YouTube search opened in the default browser.",
            data={"query": query, "mode": "results"},
        )

    def _open_video(self, args: Mapping[str, Any]) -> ToolResult:
        raw_video_id = str(args.get("video_id", "")).strip()
        raw_url = str(args.get("url", "")).strip()

        video_id: str | None = None
        source: str | None = None
        if raw_video_id:
            if not VIDEO_ID_PATTERN.fullmatch(raw_video_id):
                return ToolResult(
                    success=False,
                    message="Invalid YouTube video id.",
                    error="YouTube video ids must be 11 URL-safe characters.",
                    data={
                        "tool_name": self.name,
                        "action": "play_video",
                        "opened": False,
                    },
                )
            video_id = raw_video_id
            source = "video_id"
        elif raw_url:
            video_id = _extract_youtube_video_id(raw_url)
            source = "url"

        if not video_id:
            return ToolResult(
                success=False,
                message="A valid YouTube video id or URL is required.",
                error="Missing or unsupported YouTube video reference.",
                data={
                    "tool_name": self.name,
                    "action": "play_video",
                    "opened": False,
                    "source": source,
                },
            )

        url = "https://www.youtube.com/watch?" + urlencode({"v": video_id})
        return self._open_url(
            url=url,
            action="play_video",
            success_message="YouTube video URL opened in the default browser.",
            data={"video_id": video_id, "mode": "watch", "source": source},
        )

    def _open_url(
        self,
        *,
        url: str,
        action: str,
        success_message: str,
        data: dict[str, Any],
    ) -> ToolResult:
        try:
            opened = self._opener(url)
        except Exception as exc:
            return ToolResult(
                success=False,
                message="Browser opener failed.",
                error=str(exc),
                data={
                    "tool_name": self.name,
                    "action": action,
                    "url": url,
                    "opened": False,
                    **data,
                },
            )

        if not opened:
            return ToolResult(
                success=False,
                message="Browser did not accept the YouTube URL.",
                error="webbrowser.open_new_tab returned False.",
                data={
                    "tool_name": self.name,
                    "action": action,
                    "url": url,
                    "opened": False,
                    **data,
                },
            )

        return ToolResult(
            success=True,
            message=success_message,
            data={
                "tool_name": self.name,
                "action": action,
                "url": url,
                "opened": True,
                "opener": "default_browser",
                **data,
            },
        )


def _extract_youtube_video_id(url: str) -> str | None:
    parsed = urlsplit(url)
    if parsed.scheme.casefold() not in {"http", "https"}:
        return None

    host = (parsed.hostname or "").casefold()
    if host == "youtu.be":
        candidate = parsed.path.strip("/").split("/", maxsplit=1)[0]
        return candidate if VIDEO_ID_PATTERN.fullmatch(candidate) else None

    if host not in YOUTUBE_HOSTS:
        return None

    path_parts = [part for part in parsed.path.split("/") if part]
    if parsed.path == "/watch":
        candidate = parse_qs(parsed.query).get("v", [""])[0]
        return candidate if VIDEO_ID_PATTERN.fullmatch(candidate) else None

    if len(path_parts) >= 2 and path_parts[0] in {"shorts", "embed"}:
        candidate = path_parts[1]
        return candidate if VIDEO_ID_PATTERN.fullmatch(candidate) else None

    return None
