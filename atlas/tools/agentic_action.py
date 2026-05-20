from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from atlas.agent.action_loop import (
    DEFAULT_AGENTIC_ALLOWED_ACTIONS,
    SUPPORTED_AGENTIC_ACTIONS,
    ActionExecutor,
    ActionVerifier,
    AgenticActionLoop,
)
from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult
from atlas.vision.context import ScreenContextObserver, build_screen_context_observer_from_config


class AgenticActionTool(BaseTool):
    name: ClassVar[str] = "app.agentic_action"
    description: ClassVar[str] = (
        "Plan and record a fake-first vision-guided app action loop. It models "
        "semantic tool -> app adapter -> UIA -> OCR/vision -> coordinate fallback "
        "decision order, but never performs real click, type, hotkey, screenshot byte "
        "dump, or app mutation."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.HIGH
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "goal": {
                "type": "string",
                "minLength": 1,
                "maxLength": 500,
                "description": "Bounded user goal for the fake-first action loop.",
            },
            "target_app": {
                "type": "string",
                "maxLength": 80,
                "description": (
                    "Expected active target app, such as spotify, chrome, whatsapp, "
                    "file explorer, vscode or youtube."
                ),
            },
            "allowed_actions": {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": list(SUPPORTED_AGENTIC_ACTIONS),
                },
                "maxItems": len(SUPPORTED_AGENTIC_ACTIONS),
                "uniqueItems": True,
                "description": (
                    "Action classes the loop may plan. The first fake slice needs "
                    "observe, inspect, type_text and verify for common app fixtures."
                ),
            },
            "max_steps": {
                "type": "integer",
                "minimum": 1,
                "maximum": 20,
                "default": 8,
                "description": "Maximum fake loop steps before a structured stop.",
            },
            "max_duration_seconds": {
                "type": "number",
                "minimum": 1,
                "maximum": 300,
                "default": 30,
                "description": "Maximum deterministic fake duration before a structured stop.",
            },
            "verification_target": {
                "type": "string",
                "maxLength": 240,
                "description": "Text or state the verifier should look for in the fake scene.",
            },
            "app_context": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "maxLength": 240},
                    "track": {"type": "string", "maxLength": 240},
                    "song": {"type": "string", "maxLength": 240},
                    "page_title": {"type": "string", "maxLength": 240},
                    "contact": {"type": "string", "maxLength": 240},
                    "chat": {"type": "string", "maxLength": 240},
                    "draft_message": {"type": "string", "maxLength": 500},
                    "summary_target": {"type": "string", "maxLength": 240},
                    "folder": {"type": "string", "maxLength": 240},
                    "common_folder": {"type": "string", "maxLength": 240},
                    "file_name": {"type": "string", "maxLength": 240},
                    "project": {"type": "string", "maxLength": 240},
                    "project_path": {"type": "string", "maxLength": 240},
                    "workspace_root": {"type": "string", "maxLength": 240},
                    "terminal": {"type": "string", "maxLength": 240},
                    "terminal_name": {"type": "string", "maxLength": 240},
                    "video_title": {"type": "string", "maxLength": 240},
                    "media_title": {"type": "string", "maxLength": 240},
                    "media_state": {"type": "string", "maxLength": 240},
                },
                "additionalProperties": False,
                "description": (
                    "Optional Phase 26 app-specific fake state, such as browser query, "
                    "Spotify track, WhatsApp contact, File Explorer file, VS Code project "
                    "or YouTube/web media video."
                ),
            },
            "cancel_requested": {
                "type": "boolean",
                "description": "Deterministic fake cancel guard for tests and UI stop wiring.",
            },
        },
        "required": ["goal"],
        "additionalProperties": False,
    }

    def __init__(
        self,
        *,
        observer: ScreenContextObserver | None = None,
        config: object | None = None,
        executor: ActionExecutor | None = None,
        verifier: ActionVerifier | None = None,
    ) -> None:
        active_observer = observer or build_screen_context_observer_from_config(config)
        self._loop = AgenticActionLoop(
            observer=active_observer,
            executor=executor,
            verifier=verifier,
        )

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        data = self._loop.run(
            goal=_optional_text(args.get("goal"), max_length=500),
            target_app=_optional_text(args.get("target_app"), max_length=80),
            allowed_actions=_allowed_actions(args.get("allowed_actions")),
            max_steps=_optional_int(args.get("max_steps"), default=8),
            max_duration_seconds=_optional_float(
                args.get("max_duration_seconds"),
                default=30.0,
            ),
            verification_target=_optional_text(
                args.get("verification_target"),
                max_length=240,
            ),
            app_context=_optional_app_context(args.get("app_context")),
            cancel_requested=_optional_bool(args.get("cancel_requested"), default=False),
        )
        data["tool_name"] = self.name
        status = str(data.get("status") or "")
        stop = data.get("stop") if isinstance(data.get("stop"), dict) else None
        reason = str(stop.get("reason")) if stop else ""

        if status == "completed":
            return ToolResult(
                success=True,
                message="Agentic action plan recorded in fake mode.",
                data=data,
            )
        if status == "rejected":
            return ToolResult(
                success=False,
                message="Agentic action request rejected safely.",
                error=reason or "agentic_action_rejected",
                data=data,
            )
        return ToolResult(
            success=False,
            message="Agentic action loop stopped safely before mutation.",
            error=reason or "agentic_action_stopped",
            data=data,
        )


def _allowed_actions(value: Any) -> tuple[str, ...] | None:
    if value is None:
        return DEFAULT_AGENTIC_ALLOWED_ACTIONS
    if not isinstance(value, list | tuple):
        return ()
    return tuple(str(action) for action in value)


def _optional_text(value: Any, *, max_length: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        return ""
    cleaned = " ".join(value.strip().split())
    if len(cleaned) > max_length:
        return cleaned[:max_length]
    return cleaned


def _optional_app_context(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        return {}
    allowed_keys = {
        "query",
        "track",
        "song",
        "page_title",
        "contact",
        "chat",
        "draft_message",
        "summary_target",
        "folder",
        "common_folder",
        "file_name",
        "project",
        "project_path",
        "workspace_root",
        "terminal",
        "terminal_name",
        "video_title",
        "media_title",
        "media_state",
    }
    context: dict[str, Any] = {}
    for key in allowed_keys:
        max_length = 500 if key == "draft_message" else 240
        text = _optional_text(value.get(key), max_length=max_length)
        if text:
            context[key] = text
    return context


def _optional_bool(value: Any, *, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if normalized in {"1", "true", "yes", "y", "on"}:
            return True
        if normalized in {"0", "false", "no", "n", "off"}:
            return False
    return default


def _optional_int(value: Any, *, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _optional_float(value: Any, *, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default

