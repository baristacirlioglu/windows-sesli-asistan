from __future__ import annotations

from dataclasses import dataclass, field

from atlas.ui.confirmation import ConfirmationViewModel


@dataclass
class TrayApp:
    running: bool = False
    status_message: str = ""
    memory_enabled: bool = True
    pending_confirmations: dict[str, ConfirmationViewModel] = field(default_factory=dict)
    closed_confirmations: list[tuple[str, str]] = field(default_factory=list)

    def start(self) -> None:
        self.running = True

    def stop(self) -> None:
        self.running = False

    def show_confirmation(self, confirmation: ConfirmationViewModel) -> None:
        self.pending_confirmations[confirmation.action_id] = confirmation
        self.status_message = f"Pending confirmation: {confirmation.tool_name}"

    def close_confirmation(self, action_id: str, outcome: str) -> None:
        self.pending_confirmations.pop(action_id, None)
        self.closed_confirmations.append((action_id, outcome))
        self.status_message = f"Confirmation {outcome}: {action_id}"

    def set_memory_enabled(self, enabled: bool) -> None:
        self.memory_enabled = enabled
        self.status_message = "Memory enabled" if enabled else "Memory disabled"
