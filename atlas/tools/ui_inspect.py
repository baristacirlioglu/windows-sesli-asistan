from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult
from atlas.vision.context import ScreenContextObserver, build_screen_context_observer_from_config
from atlas.vision.element_finder import MIN_CONFIDENT_CANDIDATE, find_element_candidates
from atlas.vision.models import ElementQuery


class UIInspectTool(BaseTool):
    name: ClassVar[str] = "ui.inspect"
    description: ClassVar[str] = (
        "Inspect the current fake-first screen scene when screen context is enabled. "
        "Returns masked active-window, OCR/text, accessibility summaries and optional "
        "element candidates; never captures full screenshot bytes or performs actions."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.MEDIUM
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Optional exact text/name/value to find in UIA or OCR blocks.",
            },
            "role": {
                "type": "string",
                "description": "Optional accessibility role to target, such as button or edit.",
            },
            "limit": {
                "type": "integer",
                "minimum": 1,
                "maximum": 20,
                "description": "Maximum element candidates to return.",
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
        element_query = _element_query_from_args(
            args,
            default_limit=self._observer.settings.ui_inspect_max_candidates,
        )
        scene = self._observer.inspect_scene(
            max_text_blocks=self._observer.settings.max_text_blocks,
            max_accessibility_elements=self._observer.settings.uia_max_elements,
        )
        data = scene.to_tool_data(
            max_text_blocks=self._observer.settings.max_text_blocks,
            max_accessibility_elements=self._observer.settings.uia_max_elements,
        )
        data["candidate_search"] = _candidate_search_payload(
            scene=scene,
            element_query=element_query,
            max_candidates=self._observer.settings.ui_inspect_max_candidates,
        )

        if not scene.enabled:
            return ToolResult(
                success=False,
                message="Screen context is disabled. No UI inspection was taken.",
                error="ATLAS_SCREEN_CONTEXT_ENABLED is false.",
                data=data,
            )

        if scene.paused:
            return ToolResult(
                success=False,
                message="Screen context is paused. No UI inspection was taken.",
                error="Screen context is paused.",
                data=data,
            )

        if scene.error:
            return ToolResult(
                success=False,
                message="UI scene could not be inspected safely.",
                error=scene.error,
                data=data,
            )

        candidate_search = data["candidate_search"]
        if candidate_search["attempted"] and not candidate_search["target_found"]:
            return ToolResult(
                success=True,
                message="UI scene inspected; no confident element candidate was found.",
                data=data,
            )

        return ToolResult(
            success=True,
            message="UI scene inspected safely.",
            data=data,
        )


def _element_query_from_args(
    args: Mapping[str, Any],
    *,
    default_limit: int,
) -> ElementQuery:
    query = _optional_text(args.get("query"), max_length=120)
    role = _optional_text(args.get("role"), max_length=60).casefold()
    limit = _optional_int(args.get("limit"), default=default_limit, minimum=1, maximum=20)
    return ElementQuery(query=query, role=role, limit=limit)


def _candidate_search_payload(
    *,
    scene: object,
    element_query: ElementQuery,
    max_candidates: int,
) -> dict[str, Any]:
    if not element_query.has_targeting:
        return {
            "attempted": False,
            "query": "",
            "role": "",
            "limit": max_candidates,
            "target_found": False,
            "min_confidence": MIN_CONFIDENT_CANDIDATE,
            "candidate_count": 0,
            "candidates": [],
        }

    bounded_query = ElementQuery(
        query=element_query.query,
        role=element_query.role,
        limit=min(max_candidates, element_query.limit),
    )
    candidates = find_element_candidates(scene, bounded_query)
    target_found = bool(candidates and candidates[0].confidence >= MIN_CONFIDENT_CANDIDATE)
    return {
        "attempted": True,
        "query": bounded_query.query,
        "role": bounded_query.role,
        "limit": bounded_query.limit,
        "target_found": target_found,
        "min_confidence": MIN_CONFIDENT_CANDIDATE,
        "candidate_count": len(candidates),
        "candidates": [candidate.to_safe_dict() for candidate in candidates],
    }


def _optional_text(value: Any, *, max_length: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        return ""
    cleaned = value.strip()
    if len(cleaned) > max_length:
        return cleaned[:max_length]
    return cleaned


def _optional_int(value: Any, *, default: int, minimum: int, maximum: int) -> int:
    if value is None or value == "":
        return max(minimum, min(maximum, int(default)))
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return max(minimum, min(maximum, int(default)))
    return max(minimum, min(maximum, parsed))
