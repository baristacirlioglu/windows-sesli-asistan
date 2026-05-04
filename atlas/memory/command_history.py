from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True)
class CommandHistoryEntry:
    command: str
    created_at: datetime


class CommandHistory:
    def __init__(self) -> None:
        self._entries: list[CommandHistoryEntry] = []

    def add(self, command: str) -> CommandHistoryEntry:
        entry = CommandHistoryEntry(command=command, created_at=datetime.now(UTC))
        self._entries.append(entry)
        return entry

    def list_recent(self, limit: int = 20) -> list[CommandHistoryEntry]:
        return self._entries[-limit:]
