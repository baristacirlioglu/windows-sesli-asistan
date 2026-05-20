from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from atlas.safety.masking import content_preview, mask_sensitive_data, sanitize_text


@dataclass(frozen=True)
class ActionStep:
    step_id: str
    action: str
    strategy: str
    description: str
    target_query: str = ""
    target_role: str = ""
    expected_outcome: str = ""
    candidate_search: dict[str, Any] | None = None
    evidence: dict[str, Any] = field(default_factory=dict)
    decision_order: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    estimated_duration_seconds: float = 1.0

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "step_id": sanitize_text(self.step_id),
            "action": sanitize_text(self.action),
            "strategy": sanitize_text(self.strategy),
            "description": sanitize_text(self.description),
            "target_query_preview": content_preview(self.target_query, limit=80)
            if self.target_query
            else None,
            "target_role": sanitize_text(self.target_role),
            "expected_outcome": sanitize_text(self.expected_outcome),
            "candidate_search": mask_sensitive_data(self.candidate_search)
            if self.candidate_search
            else None,
            "evidence": mask_sensitive_data(self.evidence),
            "decision_order": mask_sensitive_data(list(self.decision_order)),
            "estimated_duration_seconds": max(0.0, float(self.estimated_duration_seconds)),
        }


@dataclass(frozen=True)
class TaskPlan:
    plan_id: str
    goal: str
    target_app: str
    allowed_actions: tuple[str, ...]
    max_steps: int
    max_duration_seconds: float
    verification_target: str
    steps: tuple[ActionStep, ...]
    strategy_order: tuple[str, ...]
    app_pack: dict[str, Any] = field(default_factory=dict)

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "plan_id": sanitize_text(self.plan_id),
            "goal_preview": content_preview(self.goal, limit=120),
            "target_app": sanitize_text(self.target_app),
            "allowed_actions": [sanitize_text(action) for action in self.allowed_actions],
            "max_steps": max(0, int(self.max_steps)),
            "max_duration_seconds": max(0.0, float(self.max_duration_seconds)),
            "verification_target_preview": content_preview(
                self.verification_target,
                limit=120,
            )
            if self.verification_target
            else None,
            "step_count": len(self.steps),
            "steps": [step.to_safe_dict() for step in self.steps],
            "strategy_order": [sanitize_text(strategy) for strategy in self.strategy_order],
            "app_pack": mask_sensitive_data(self.app_pack) if self.app_pack else None,
        }


@dataclass(frozen=True)
class ActionExecutionRecord:
    step_id: str
    action: str
    strategy: str
    status: str = "fake_recorded"
    executed: bool = False
    real_desktop_mutation: bool = False
    details: dict[str, Any] = field(default_factory=dict)

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "step_id": sanitize_text(self.step_id),
            "action": sanitize_text(self.action),
            "strategy": sanitize_text(self.strategy),
            "status": sanitize_text(self.status),
            "executed": self.executed,
            "real_desktop_mutation": self.real_desktop_mutation,
            "details": mask_sensitive_data(self.details),
        }


@dataclass(frozen=True)
class VerificationRecord:
    step_id: str
    verified: bool
    status: str
    method: str = "fake_verifier"
    observe_after_action: bool = True
    details: dict[str, Any] = field(default_factory=dict)

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "step_id": sanitize_text(self.step_id),
            "verified": self.verified,
            "status": sanitize_text(self.status),
            "method": sanitize_text(self.method),
            "observe_after_action": self.observe_after_action,
            "details": mask_sensitive_data(self.details),
        }


@dataclass(frozen=True)
class StopCondition:
    reason: str
    category: str
    message: str
    recoverable: bool = True
    failed_step_id: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "reason": sanitize_text(self.reason),
            "category": sanitize_text(self.category),
            "message": sanitize_text(self.message),
            "recoverable": self.recoverable,
            "failed_step_id": sanitize_text(self.failed_step_id) if self.failed_step_id else None,
            "details": mask_sensitive_data(self.details),
        }

