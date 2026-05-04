from __future__ import annotations

from dataclasses import dataclass

from jarvis.safety.risk import RiskLevel


@dataclass(frozen=True)
class SafetyDecision:
    allowed: bool
    requires_confirmation: bool
    should_explain: bool
    reason: str


class SafetyPolicy:
    def __init__(self, confirm_high_risk: bool = True) -> None:
        self.confirm_high_risk = confirm_high_risk

    def evaluate(self, risk_level: RiskLevel) -> SafetyDecision:
        if risk_level is RiskLevel.LOW:
            return SafetyDecision(
                allowed=True,
                requires_confirmation=False,
                should_explain=False,
                reason="Low risk action can run directly.",
            )

        if risk_level is RiskLevel.MEDIUM:
            return SafetyDecision(
                allowed=True,
                requires_confirmation=False,
                should_explain=True,
                reason="Medium risk action will be logged and explained to the user.",
            )

        if self.confirm_high_risk:
            return SafetyDecision(
                allowed=False,
                requires_confirmation=True,
                should_explain=True,
                reason="High risk action requires explicit user confirmation.",
            )

        return SafetyDecision(
            allowed=False,
            requires_confirmation=False,
            should_explain=True,
            reason="High risk actions are disabled because confirmation is not enabled.",
        )

    def can_run_without_confirmation(self, risk_level: RiskLevel) -> bool:
        decision = self.evaluate(risk_level)
        return decision.allowed and not decision.requires_confirmation
