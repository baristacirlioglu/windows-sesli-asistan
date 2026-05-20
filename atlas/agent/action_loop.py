from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from atlas.agent.models import (
    ActionExecutionRecord,
    ActionStep,
    StopCondition,
    TaskPlan,
    VerificationRecord,
)
from atlas.safety.masking import content_preview, sanitize_text
from atlas.vision.context import ScreenContextObserver
from atlas.vision.element_finder import build_candidate_search_payload
from atlas.vision.models import ElementQuery, ScreenScene

AGENTIC_ACTION_SCHEMA_VERSION = "atlas.agentic_action.v1"
SUPPORTED_AGENTIC_ACTIONS: tuple[str, ...] = (
    "observe",
    "inspect",
    "type_text",
    "press_key",
    "hotkey",
    "click",
    "wait",
    "verify",
    "open_app",
    "semantic_tool",
    "app_adapter",
)
DEFAULT_AGENTIC_ALLOWED_ACTIONS: tuple[str, ...] = (
    "observe",
    "inspect",
    "type_text",
    "verify",
)
SPOTIFY_FAKE_REQUIRED_ACTIONS = DEFAULT_AGENTIC_ALLOWED_ACTIONS
STRATEGY_ORDER: tuple[str, ...] = (
    "semantic_tool",
    "app_adapter",
    "uia",
    "ocr_vision",
    "coordinate",
)


class ActionExecutor(Protocol):
    def execute(self, step: ActionStep) -> ActionExecutionRecord:
        raise NotImplementedError


class ActionVerifier(Protocol):
    def verify(self, step: ActionStep, scene: ScreenScene) -> VerificationRecord:
        raise NotImplementedError


@dataclass
class RecordingFakeActionExecutor:
    records: list[ActionExecutionRecord] = field(default_factory=list)

    def execute(self, step: ActionStep) -> ActionExecutionRecord:
        record = ActionExecutionRecord(
            step_id=step.step_id,
            action=step.action,
            strategy=step.strategy,
            status="fake_recorded",
            executed=False,
            real_desktop_mutation=False,
            details={
                "policy": "phase25_fake_first_no_desktop_mutation",
                "candidate_bound": step.candidate_search is not None,
            },
        )
        self.records.append(record)
        return record


class FakeActionVerifier:
    def verify(self, step: ActionStep, scene: ScreenScene) -> VerificationRecord:
        return VerificationRecord(
            step_id=step.step_id,
            verified=True,
            status="verified_against_fake_scene",
            method="fake_observe_act_observe_contract",
            observe_after_action=True,
            details={
                "runtime_state": _runtime_state(scene),
                "real_screen_capture": False,
                "real_desktop_mutation": False,
            },
        )


class AgenticActionLoop:
    def __init__(
        self,
        *,
        observer: ScreenContextObserver,
        executor: ActionExecutor | None = None,
        verifier: ActionVerifier | None = None,
    ) -> None:
        self.observer = observer
        self.executor = executor or RecordingFakeActionExecutor()
        self.verifier = verifier or FakeActionVerifier()

    def run(
        self,
        *,
        goal: str,
        target_app: str = "",
        allowed_actions: Sequence[str] | None = None,
        max_steps: int = 8,
        max_duration_seconds: float = 30.0,
        verification_target: str = "",
        cancel_requested: bool = False,
    ) -> dict[str, Any]:
        goal = _optional_text(goal, max_length=500)
        target_app = _infer_target_app(goal=goal, target_app=target_app)
        verification_target = _optional_text(
            verification_target,
            max_length=240,
        ) or _derive_verification_target(goal)
        max_steps = _bounded_int(max_steps, default=8, minimum=1, maximum=20)
        max_duration_seconds = _bounded_float(
            max_duration_seconds,
            default=30.0,
            minimum=1.0,
            maximum=300.0,
        )

        base = _base_payload(
            goal=goal,
            target_app=target_app,
            allowed_actions=allowed_actions,
            max_steps=max_steps,
            max_duration_seconds=max_duration_seconds,
            verification_target=verification_target,
        )

        if cancel_requested:
            return _result_payload(
                status="stopped",
                stop=StopCondition(
                    reason="cancelled",
                    category="cancel",
                    message="Agentic action loop was cancelled before observation.",
                    recoverable=True,
                ),
                base=base,
            )

        if not goal:
            return _result_payload(
                status="rejected",
                stop=StopCondition(
                    reason="missing_goal",
                    category="input",
                    message="A bounded goal is required.",
                    recoverable=True,
                ),
                base=base,
            )

        if target_app != "spotify":
            return _result_payload(
                status="rejected",
                stop=StopCondition(
                    reason="unsupported_target_app",
                    category="planning",
                    message="Phase 25 first fake slice only supports the Spotify-like fixture.",
                    recoverable=True,
                    details={"supported_targets": ["spotify"]},
                ),
                base=base,
            )

        if not verification_target:
            return _result_payload(
                status="rejected",
                stop=StopCondition(
                    reason="missing_verification_target",
                    category="input",
                    message="A verification target is required for the fake Spotify flow.",
                    recoverable=True,
                ),
                base=base,
            )

        normalized_allowed, unsupported_actions = _normalize_allowed_actions(allowed_actions)
        if unsupported_actions:
            return _result_payload(
                status="rejected",
                stop=StopCondition(
                    reason="unsupported_allowed_action",
                    category="input",
                    message="allowed_actions contains an unsupported action.",
                    recoverable=True,
                    details={
                        "unsupported_actions": unsupported_actions,
                        "supported_actions": SUPPORTED_AGENTIC_ACTIONS,
                    },
                ),
                base={**base, "allowed_actions": list(normalized_allowed)},
            )

        missing_actions = tuple(
            action for action in SPOTIFY_FAKE_REQUIRED_ACTIONS if action not in normalized_allowed
        )
        if missing_actions:
            return _result_payload(
                status="rejected",
                stop=StopCondition(
                    reason="disallowed_action",
                    category="policy",
                    message="The requested plan needs an action outside allowed_actions.",
                    recoverable=True,
                    details={
                        "missing_required_actions": missing_actions,
                        "required_actions": SPOTIFY_FAKE_REQUIRED_ACTIONS,
                    },
                ),
                base={**base, "allowed_actions": list(normalized_allowed)},
            )

        scene = self.observer.inspect_scene(
            max_text_blocks=self.observer.settings.max_text_blocks,
            max_accessibility_elements=self.observer.settings.uia_max_elements,
        )
        scene_summary = _scene_summary(scene)

        if not scene.enabled:
            return _result_payload(
                status="stopped",
                stop=StopCondition(
                    reason="screen_context_disabled",
                    category="screen_context",
                    message="Screen context is disabled; no provider action was taken.",
                    recoverable=True,
                ),
                base={**base, "allowed_actions": list(normalized_allowed)},
                scene_summary=scene_summary,
            )

        if scene.paused:
            return _result_payload(
                status="stopped",
                stop=StopCondition(
                    reason="screen_context_paused",
                    category="screen_context",
                    message="Screen context is paused; no provider action was taken.",
                    recoverable=True,
                ),
                base={**base, "allowed_actions": list(normalized_allowed)},
                scene_summary=scene_summary,
            )

        if scene.error:
            return _result_payload(
                status="stopped",
                stop=StopCondition(
                    reason="screen_context_error",
                    category="screen_context",
                    message="Screen context could not be inspected safely.",
                    recoverable=True,
                    details={"error": scene.error},
                ),
                base={**base, "allowed_actions": list(normalized_allowed)},
                scene_summary=scene_summary,
            )

        if not _window_matches_target(scene, target_app):
            return _result_payload(
                status="stopped",
                stop=StopCondition(
                    reason="wrong_window",
                    category="safety",
                    message="Active window does not match the requested target app.",
                    recoverable=True,
                    details={"target_app": target_app},
                ),
                base={**base, "allowed_actions": list(normalized_allowed)},
                scene_summary=scene_summary,
            )

        sensitive = _sensitive_scene_details(scene)
        if sensitive:
            return _result_payload(
                status="stopped",
                stop=StopCondition(
                    reason="sensitive_screen",
                    category="safety",
                    message="Secret-like content is visible; action loop stopped before mutation.",
                    recoverable=True,
                    details=sensitive,
                ),
                base={**base, "allowed_actions": list(normalized_allowed)},
                scene_summary=scene_summary,
            )

        plan = build_spotify_search_play_plan(
            goal=goal,
            target_app=target_app,
            allowed_actions=normalized_allowed,
            max_steps=max_steps,
            max_duration_seconds=max_duration_seconds,
            verification_target=verification_target,
            scene=scene,
            max_candidates=self.observer.settings.ui_inspect_max_candidates,
        )
        candidate_stop = _candidate_stop_condition(plan)
        if candidate_stop:
            return _result_payload(
                status="stopped",
                stop=candidate_stop,
                base={**base, "allowed_actions": list(normalized_allowed)},
                scene_summary=scene_summary,
                plan=plan,
            )

        execution_trace: list[ActionExecutionRecord] = []
        verification_trace: list[VerificationRecord] = []
        elapsed_seconds = 0.0
        for index, step in enumerate(plan.steps):
            if index >= max_steps:
                return _result_payload(
                    status="stopped",
                    stop=StopCondition(
                        reason="max_steps_exceeded",
                        category="guard",
                        message="The loop reached max_steps before the plan completed.",
                        recoverable=True,
                        failed_step_id=step.step_id,
                        details={"max_steps": max_steps, "completed_steps": index},
                    ),
                    base={**base, "allowed_actions": list(normalized_allowed)},
                    scene_summary=scene_summary,
                    plan=plan,
                    execution_trace=tuple(execution_trace),
                    verification_trace=tuple(verification_trace),
                )
            estimated = max(0.0, float(step.estimated_duration_seconds))
            if elapsed_seconds + estimated > max_duration_seconds:
                return _result_payload(
                    status="stopped",
                    stop=StopCondition(
                        reason="max_duration_exceeded",
                        category="guard",
                        message="The loop reached max_duration_seconds before the plan completed.",
                        recoverable=True,
                        failed_step_id=step.step_id,
                        details={
                            "max_duration_seconds": max_duration_seconds,
                            "elapsed_seconds": elapsed_seconds,
                        },
                    ),
                    base={**base, "allowed_actions": list(normalized_allowed)},
                    scene_summary=scene_summary,
                    plan=plan,
                    execution_trace=tuple(execution_trace),
                    verification_trace=tuple(verification_trace),
                )

            execution_trace.append(self.executor.execute(step))
            verification_trace.append(self.verifier.verify(step, scene))
            elapsed_seconds += estimated

        return _result_payload(
            status="completed",
            stop=None,
            base={**base, "allowed_actions": list(normalized_allowed)},
            scene_summary=scene_summary,
            plan=plan,
            execution_trace=tuple(execution_trace),
            verification_trace=tuple(verification_trace),
            elapsed_seconds=elapsed_seconds,
        )


def build_spotify_search_play_plan(
    *,
    goal: str,
    target_app: str,
    allowed_actions: tuple[str, ...],
    max_steps: int,
    max_duration_seconds: float,
    verification_target: str,
    scene: ScreenScene,
    max_candidates: int,
) -> TaskPlan:
    search_query = ElementQuery(query="Search", role="edit", limit=max_candidates)
    result_query = ElementQuery(query=verification_target, role="text", limit=max_candidates)
    play_query = ElementQuery(query="Play", role="button", limit=max_candidates)
    search_candidate = build_candidate_search_payload(
        scene=scene,
        element_query=search_query,
        max_candidates=max_candidates,
    )
    result_candidate = build_candidate_search_payload(
        scene=scene,
        element_query=result_query,
        max_candidates=max_candidates,
    )
    play_candidate = build_candidate_search_payload(
        scene=scene,
        element_query=play_query,
        max_candidates=max_candidates,
    )
    search_strategy = _selected_strategy(search_candidate)
    result_strategy = _selected_strategy(result_candidate)
    steps = (
        ActionStep(
            step_id="observe.initial",
            action="observe",
            strategy="screen_context",
            description="Observe the active window and safe screen scene metadata.",
            expected_outcome="Spotify-like window scene is available.",
            decision_order=_decision_order("screen_context"),
        ),
        ActionStep(
            step_id="find.search_edit",
            action="inspect",
            strategy=search_strategy,
            description="Find the Spotify-like search edit control.",
            target_query="Search",
            target_role="edit",
            expected_outcome="A confident search edit candidate is selected.",
            candidate_search=search_candidate,
            decision_order=_decision_order(search_strategy),
        ),
        ActionStep(
            step_id="type.query_text",
            action="type_text",
            strategy=search_strategy,
            description="Record a fake type-text action bound to the search edit candidate.",
            target_query="Search",
            target_role="edit",
            expected_outcome="The verification target would be typed into the search field.",
            candidate_search=search_candidate,
            evidence={
                "input_text_preview": content_preview(verification_target, limit=96),
                "fake_action_only": True,
                "real_keyboard_input": False,
            },
            decision_order=_decision_order(search_strategy),
        ),
        ActionStep(
            step_id="find_result.play.verify",
            action="verify",
            strategy=result_strategy,
            description="Find the expected result/play affordance and verify fake playback intent.",
            target_query=verification_target,
            target_role="text",
            expected_outcome="Result and play evidence are present in the fake scene.",
            candidate_search=result_candidate,
            evidence={
                "play_candidate_search": play_candidate,
                "fake_playback_only": True,
                "real_click": False,
                "real_hotkey": False,
            },
            decision_order=_decision_order(result_strategy),
        ),
    )
    return TaskPlan(
        plan_id="phase25.spotify_search_play.fake.v1",
        goal=goal,
        target_app=target_app,
        allowed_actions=allowed_actions,
        max_steps=max_steps,
        max_duration_seconds=max_duration_seconds,
        verification_target=verification_target,
        steps=steps,
        strategy_order=STRATEGY_ORDER,
    )


def _candidate_stop_condition(plan: TaskPlan) -> StopCondition | None:
    for step in plan.steps:
        for label, candidate_search in _candidate_searches(step):
            if not candidate_search.get("attempted"):
                continue
            if candidate_search.get("target_found"):
                continue
            reason = str(candidate_search.get("reason") or "candidate_not_found")
            return StopCondition(
                reason=reason,
                category="candidate_confidence",
                message="No confident UI target was selected; fake execution was not started.",
                recoverable=True,
                failed_step_id=step.step_id,
                details={
                    "candidate_label": label,
                    "candidate_search": candidate_search,
                    "recovery_action": _candidate_recovery_action(reason),
                },
            )
    return None


def _candidate_searches(step: ActionStep) -> tuple[tuple[str, dict[str, Any]], ...]:
    searches: list[tuple[str, dict[str, Any]]] = []
    if step.candidate_search:
        searches.append(("primary", step.candidate_search))
    play_candidate = step.evidence.get("play_candidate_search")
    if isinstance(play_candidate, dict):
        searches.append(("play", play_candidate))
    return tuple(searches)


def _result_payload(
    *,
    status: str,
    stop: StopCondition | None,
    base: dict[str, Any],
    scene_summary: dict[str, Any] | None = None,
    plan: TaskPlan | None = None,
    execution_trace: tuple[ActionExecutionRecord, ...] = (),
    verification_trace: tuple[VerificationRecord, ...] = (),
    elapsed_seconds: float = 0.0,
) -> dict[str, Any]:
    return {
        "schema_version": AGENTIC_ACTION_SCHEMA_VERSION,
        "status": status,
        "completed": status == "completed",
        "fake_first": True,
        "real_desktop_mutation": False,
        "full_screenshot_included": False,
        "diagnostics_screenshot_dumped": False,
        "request": base,
        "scene": scene_summary,
        "plan": plan.to_safe_dict() if plan else None,
        "execution_trace": [record.to_safe_dict() for record in execution_trace],
        "verification_trace": [record.to_safe_dict() for record in verification_trace],
        "elapsed_seconds": max(0.0, float(elapsed_seconds)),
        "stop": stop.to_safe_dict() if stop else None,
        "recovery": _recovery_payload(stop),
    }


def _base_payload(
    *,
    goal: str,
    target_app: str,
    allowed_actions: Sequence[str] | None,
    max_steps: int,
    max_duration_seconds: float,
    verification_target: str,
) -> dict[str, Any]:
    normalized_allowed, _unsupported = _normalize_allowed_actions(allowed_actions)
    return {
        "goal_preview": content_preview(goal, limit=120) if goal else None,
        "target_app": sanitize_text(target_app),
        "allowed_actions": list(normalized_allowed),
        "max_steps": max_steps,
        "max_duration_seconds": max_duration_seconds,
        "verification_target_preview": content_preview(verification_target, limit=120)
        if verification_target
        else None,
    }


def _scene_summary(scene: ScreenScene) -> dict[str, Any]:
    return {
        "screen_context_enabled": scene.enabled,
        "screen_context_paused": scene.paused,
        "runtime_state": _runtime_state(scene),
        "inspect_attempted": scene.inspect_attempted,
        "active_window": scene.active_window.to_safe_dict() if scene.active_window else None,
        "source_availability": scene.source_availability.to_safe_dict()
        if scene.source_availability
        else None,
        "privacy": scene.privacy.to_safe_dict(),
        "error": sanitize_text(scene.error) if scene.error else None,
    }


def _runtime_state(scene: ScreenScene) -> str:
    if not scene.enabled:
        return "disabled"
    if scene.paused:
        return "paused"
    return "running"


def _normalize_allowed_actions(
    allowed_actions: Sequence[str] | None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if allowed_actions is None:
        return DEFAULT_AGENTIC_ALLOWED_ACTIONS, ()
    normalized: list[str] = []
    unsupported: list[str] = []
    for action in allowed_actions:
        value = str(action).strip().casefold()
        if not value:
            continue
        if value not in SUPPORTED_AGENTIC_ACTIONS:
            unsupported.append(value)
            continue
        if value not in normalized:
            normalized.append(value)
    return tuple(normalized), tuple(unsupported)


def _infer_target_app(*, goal: str, target_app: str) -> str:
    requested = _optional_text(target_app, max_length=80).casefold()
    if requested:
        return _canonical_app(requested)
    if "spotify" in goal.casefold():
        return "spotify"
    return requested


def _canonical_app(value: str) -> str:
    normalized = " ".join(value.strip().casefold().split())
    aliases = {
        "spotify.exe": "spotify",
        "spotify desktop": "spotify",
        "spotify": "spotify",
    }
    return aliases.get(normalized, normalized)


def _derive_verification_target(goal: str) -> str:
    cleaned = goal
    for token in (
        "spotify",
        "Spotify",
        "ara",
        "cal",
        "çal",
        "play",
        "oynat",
        "sarki",
        "şarki",
        "şarkı",
    ):
        cleaned = cleaned.replace(token, " ")
    return _optional_text(" ".join(cleaned.split()), max_length=240)


def _window_matches_target(scene: ScreenScene, target_app: str) -> bool:
    if not target_app:
        return True
    if scene.active_window is None:
        return False
    haystack = (
        f"{scene.active_window.process_name} {scene.active_window.title}"
        .casefold()
        .replace(".exe", "")
    )
    aliases = {
        "spotify": ("spotify",),
    }
    return any(alias in haystack for alias in aliases.get(target_app, (target_app,)))


def _sensitive_scene_details(scene: ScreenScene) -> dict[str, Any] | None:
    ocr_hits = sum(1 for block in scene.text_blocks if sanitize_text(block.text) != block.text)
    accessibility_hits = 0
    for element in scene.accessibility_elements:
        name_is_sensitive = sanitize_text(element.name) != element.name
        value_is_sensitive = sanitize_text(element.value) != element.value
        if name_is_sensitive or value_is_sensitive:
            accessibility_hits += 1
    if ocr_hits <= 0 and accessibility_hits <= 0:
        return None
    return {
        "policy": "stop_on_secret_like_visible_content",
        "ocr_secret_like_count": ocr_hits,
        "accessibility_secret_like_count": accessibility_hits,
    }


def _selected_strategy(candidate_search: dict[str, Any]) -> str:
    candidates = candidate_search.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return "none"
    source = str(candidates[0].get("source", "")).casefold()
    if source == "accessibility":
        return "uia"
    if source in {"ocr", "text"}:
        return "ocr_vision"
    return "coordinate"


def _decision_order(selected_strategy: str) -> tuple[dict[str, Any], ...]:
    return tuple(
        {
            "layer": strategy,
            "selected": strategy == selected_strategy,
            "available": strategy in {"uia", "ocr_vision", "coordinate"},
            "reason": _strategy_reason(strategy, selected_strategy),
        }
        for strategy in STRATEGY_ORDER
    )


def _strategy_reason(strategy: str, selected_strategy: str) -> str:
    if strategy == selected_strategy:
        return "selected_for_phase25_fake_plan"
    if strategy == "semantic_tool":
        return "no_direct_spotify_search_tool_in_phase25_fake_slice"
    if strategy == "app_adapter":
        return "common_app_packs_start_in_phase26"
    if strategy == "coordinate":
        return "fallback_modelled_but_not_used"
    return "not_selected"


def _candidate_recovery_action(reason: str) -> str:
    if reason == "ambiguous":
        return "ask_user_to_choose_between_candidates"
    if reason == "low_confidence":
        return "observe_again_or_request_clearer_target"
    if reason == "no_match":
        return "request_target_clarification"
    return "stop_without_mutation"


def _recovery_payload(stop: StopCondition | None) -> dict[str, Any]:
    if stop is None:
        return {"state": "not_needed", "available": False}
    recovery_actions = {
        "cancelled": "no_recovery_user_cancelled",
        "wrong_window": "ask_user_to_focus_or_open_target_app",
        "sensitive_screen": "pause_and_ask_user_to_hide_sensitive_content",
        "max_steps_exceeded": "retry_with_higher_max_steps_after_user_intent",
        "max_duration_exceeded": "retry_with_higher_max_duration_after_user_intent",
        "disallowed_action": "expand_allowed_actions_or_choose_safer_goal",
    }
    return {
        "state": "available" if stop.recoverable else "blocked",
        "available": stop.recoverable,
        "suggested_action": recovery_actions.get(stop.reason, "ask_user_for_clarification"),
    }


def _optional_text(value: Any, *, max_length: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        return ""
    cleaned = " ".join(value.strip().split())
    if len(cleaned) > max_length:
        return cleaned[:max_length]
    return cleaned


def _bounded_int(value: Any, *, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _bounded_float(value: Any, *, default: float, minimum: float, maximum: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))
