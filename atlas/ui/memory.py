from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class MemoryViewModel:
    status: dict[str, Any] = field(default_factory=dict)
    preferences: list[dict[str, Any]] = field(default_factory=list)
    command_history: list[dict[str, Any]] = field(default_factory=list)
    conversation_summaries: list[dict[str, Any]] = field(default_factory=list)


class HeadlessMemoryUI:
    def __init__(self) -> None:
        self.latest_view: MemoryViewModel | None = None
        self.memory_enabled: bool | None = None
        self.delete_events: list[tuple[str, str]] = []

    def show_memory(self, snapshot: dict[str, Any]) -> MemoryViewModel:
        view = MemoryViewModel(
            status=dict(snapshot.get("status", {})),
            preferences=list(snapshot.get("preferences", [])),
            command_history=list(snapshot.get("command_history", [])),
            conversation_summaries=list(snapshot.get("conversation_summaries", [])),
        )
        self.latest_view = view
        effective_enabled = view.status.get("effective_enabled")
        self.memory_enabled = effective_enabled if isinstance(effective_enabled, bool) else None
        return view

    def set_memory_enabled(self, enabled: bool) -> None:
        self.memory_enabled = enabled

    def mark_deleted(self, target: str, outcome: str) -> None:
        self.delete_events.append((target, outcome))
