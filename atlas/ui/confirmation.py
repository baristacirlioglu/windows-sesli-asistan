from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class ConfirmationViewModel:
    action_id: str
    title: str
    tool_name: str
    risk_level: str
    description: str
    arguments_preview: dict[str, Any]
    requested_at_utc: str
    expires_at_utc: str | None
    status_text: str = ""
    spoken_prompt: str = ""


class ConfirmationUI(Protocol):
    def show_confirmation(self, confirmation: ConfirmationViewModel) -> None:
        raise NotImplementedError

    def close_confirmation(self, action_id: str, outcome: str) -> None:
        raise NotImplementedError


@dataclass
class HeadlessConfirmationUI:
    pending_confirmations: dict[str, ConfirmationViewModel] = field(default_factory=dict)
    closed_confirmations: list[tuple[str, str]] = field(default_factory=list)

    def show_confirmation(self, confirmation: ConfirmationViewModel) -> None:
        self.pending_confirmations[confirmation.action_id] = confirmation

    def close_confirmation(self, action_id: str, outcome: str) -> None:
        self.pending_confirmations.pop(action_id, None)
        self.closed_confirmations.append((action_id, outcome))
