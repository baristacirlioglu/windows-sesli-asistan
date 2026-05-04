from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from atlas.memory.sqlite_store import SQLiteStore


@dataclass(frozen=True)
class CommandHistoryEntry:
    id: int | None
    command: str
    created_at: str
    source: str = "local"
    metadata: dict[str, Any] | None = None


class CommandHistory:
    def __init__(self, store: SQLiteStore) -> None:
        self.store = store

    def add(
        self,
        command: str,
        *,
        source: str = "local",
        metadata: Mapping[str, Any] | None = None,
    ) -> CommandHistoryEntry:
        return _entry_from_row(self.store.add_command(command, source=source, metadata=metadata))

    def list_recent(self, limit: int = 20) -> list[CommandHistoryEntry]:
        return [_entry_from_row(row) for row in self.store.list_recent_commands(limit=limit)]


def _entry_from_row(row: Mapping[str, Any]) -> CommandHistoryEntry:
    metadata_json = row["metadata_json"] if "metadata_json" in row.keys() else None
    metadata: dict[str, Any] | None = None
    if isinstance(metadata_json, str) and metadata_json.strip():
        try:
            decoded = json.loads(metadata_json)
        except json.JSONDecodeError:
            decoded = None
        if isinstance(decoded, dict):
            metadata = decoded
    return CommandHistoryEntry(
        id=int(row["id"]),
        command=str(row["command"]),
        created_at=str(row["created_at"]),
        source=str(row["source"]),
        metadata=metadata,
    )
