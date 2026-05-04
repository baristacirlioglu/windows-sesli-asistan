from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from atlas.memory.sqlite_store import SQLiteStore


@dataclass(frozen=True)
class ConversationSummary:
    id: int
    summary: str
    created_at: str
    source: str
    message_count: int
    metadata: dict[str, Any] | None = None


class ConversationSummaries:
    def __init__(self, store: SQLiteStore) -> None:
        self.store = store

    def add(
        self,
        summary: str,
        *,
        source: str = "deterministic",
        message_count: int = 0,
        metadata: Mapping[str, Any] | None = None,
    ) -> ConversationSummary:
        row = self.store.add_conversation_summary(
            summary,
            source=source,
            message_count=message_count,
            metadata=metadata,
        )
        return _summary_from_row(row)

    def list_recent(self, limit: int = 20) -> list[ConversationSummary]:
        return [_summary_from_row(row) for row in self.store.list_conversation_summaries(limit)]


def _summary_from_row(row: Mapping[str, Any]) -> ConversationSummary:
    metadata_json = row["metadata_json"] if "metadata_json" in row.keys() else None
    metadata: dict[str, Any] | None = None
    if isinstance(metadata_json, str) and metadata_json.strip():
        try:
            decoded = json.loads(metadata_json)
        except json.JSONDecodeError:
            decoded = None
        if isinstance(decoded, dict):
            metadata = decoded
    return ConversationSummary(
        id=int(row["id"]),
        summary=str(row["summary"]),
        created_at=str(row["created_at"]),
        source=str(row["source"]),
        message_count=int(row["message_count"]),
        metadata=metadata,
    )
