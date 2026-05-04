from __future__ import annotations

from dataclasses import dataclass

from atlas.memory.sqlite_store import SQLiteStore


@dataclass(frozen=True)
class Preference:
    key: str
    value: str
    source: str = "user"
    created_at: str | None = None
    updated_at: str | None = None


class Preferences:
    def __init__(self, store: SQLiteStore) -> None:
        self.store = store

    def set(self, key: str, value: str, *, source: str = "user") -> None:
        self.store.set_preference(key, value, source=source)

    def get(self, key: str, default: str | None = None) -> str | None:
        row = self.store.get_preference(key)
        return str(row["value"]) if row else default

    def list_all(self) -> list[Preference]:
        return [
            Preference(
                key=str(row["key"]),
                value=str(row["value"]),
                source=str(row["source"]),
                created_at=str(row["created_at"]),
                updated_at=str(row["updated_at"]),
            )
            for row in self.store.list_preferences()
        ]
