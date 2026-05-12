from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult
from atlas.vision.context import ScreenContextObserver, build_screen_context_observer_from_config


class ScreenObserveTool(BaseTool):
    name: ClassVar[str] = "screen.observe"
    description: ClassVar[str] = (
        "Safely observe the active screen context when screen context is explicitly enabled. "
        "Returns masked active-window metadata and fake-first text/screenshot metadata; "
        "never returns full screenshot bytes, recording data, mouse, keyboard, or mutation."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.MEDIUM
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "include_screenshot_metadata": {
                "type": "boolean",
                "description": "Include bounded screenshot metadata. No image bytes are returned.",
            },
            "include_text": {
                "type": "boolean",
                "description": (
                    "Include masked visible text previews from the configured fake provider."
                ),
            },
            "max_text_blocks": {
                "type": "integer",
                "minimum": 0,
                "maximum": 200,
                "description": "Maximum masked text blocks to return for this observe call.",
            },
        },
        "additionalProperties": False,
    }

    def __init__(
        self,
        *,
        observer: ScreenContextObserver | None = None,
        config: object | None = None,
    ) -> None:
        self._observer = observer or build_screen_context_observer_from_config(config)

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        include_screenshot_metadata = _optional_bool(
            args.get("include_screenshot_metadata"),
            default=True,
        )
        include_text = _optional_bool(args.get("include_text"), default=True)
        max_text_blocks = _optional_int(args.get("max_text_blocks"))
        observation = self._observer.observe(
            include_screenshot_metadata=include_screenshot_metadata,
            include_text=include_text,
            max_text_blocks=max_text_blocks,
        )
        data = observation.to_tool_data(
            max_text_blocks=self._observer.settings.max_text_blocks,
            max_metadata_items=self._observer.settings.max_metadata_items,
        )

        if not observation.enabled:
            return ToolResult(
                success=False,
                message="Screen context is disabled. No screenshot or observation was taken.",
                error="ATLAS_SCREEN_CONTEXT_ENABLED is false.",
                data=data,
            )

        if observation.paused:
            return ToolResult(
                success=False,
                message="Screen context is paused. No screenshot or observation was taken.",
                error="Screen context is paused.",
                data=data,
            )

        if observation.error:
            return ToolResult(
                success=False,
                message="Screen context could not be observed safely.",
                error=observation.error,
                data=data,
            )

        return ToolResult(
            success=True,
            message="Screen context observed safely.",
            data=data,
        )


def _optional_bool(value: Any, *, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if normalized in {"1", "true", "yes", "y", "on"}:
            return True
        if normalized in {"0", "false", "no", "n", "off"}:
            return False
    return default


def _optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return max(0, min(200, int(value)))
    except (TypeError, ValueError):
        return None
