from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

from atlas.memory.command_history import CommandHistory, CommandHistoryEntry
from atlas.memory.conversation_summary import ConversationSummaries, ConversationSummary
from atlas.memory.personalization import (
    ALLOWED_PREFERENCE_KEYS,
    build_personalized_instructions,
    normalize_preference_key,
)
from atlas.memory.preferences import Preference, Preferences
from atlas.memory.sqlite_store import SCHEMA_VERSION, SQLiteStore
from atlas.realtime.instructions import REALTIME_SYSTEM_INSTRUCTIONS
from atlas.safety.masking import content_preview, sanitize_text

COMMAND_TEXT_LIMIT = 1000
SUMMARY_TEXT_LIMIT = 1200
PREFERENCE_VALUE_LIMIT = 500

_SENSITIVE_KEY_PARTS = {
    "api_key",
    "apikey",
    "access_token",
    "refresh_token",
    "token",
    "secret",
    "password",
    "passwd",
    "pwd",
    "credential",
    "authorization",
    "cookie",
}


class MemoryError(RuntimeError):
    pass


class MemoryDisabledError(MemoryError):
    pass


class InvalidMemoryPreferenceError(MemoryError):
    pass


@dataclass(frozen=True)
class MemoryStatus:
    config_enabled: bool
    stored_enabled: bool
    effective_enabled: bool
    path: str
    schema_version: int
    current_schema_version: int = SCHEMA_VERSION


class AtlasMemory:
    def __init__(
        self,
        store: SQLiteStore,
        *,
        config_enabled: bool = True,
        record_command_history: bool = True,
        record_conversation_summaries: bool = True,
    ) -> None:
        self.store = store
        if self.store.connection is None:
            self.store.connect()
        self.config_enabled = config_enabled
        self.record_command_history = record_command_history
        self.record_conversation_summaries = record_conversation_summaries
        self.preferences = Preferences(store)
        self.command_history = CommandHistory(store)
        self.conversation_summaries = ConversationSummaries(store)

    @property
    def effective_enabled(self) -> bool:
        return self.config_enabled and self.store.is_memory_enabled()

    def status(self) -> MemoryStatus:
        stored_enabled = self.store.is_memory_enabled()
        return MemoryStatus(
            config_enabled=self.config_enabled,
            stored_enabled=stored_enabled,
            effective_enabled=self.config_enabled and stored_enabled,
            path=str(self.store.path),
            schema_version=self.store.schema_version,
        )

    def set_enabled(self, enabled: bool) -> MemoryStatus:
        self.store.set_memory_enabled(enabled)
        return self.status()

    def set_preference(self, key: str, value: str, *, source: str = "user") -> Preference:
        if not self.effective_enabled:
            raise MemoryDisabledError("Memory is disabled.")

        normalized_key = normalize_preference_key(key)
        cleaned_value = _bounded_text(value, limit=PREFERENCE_VALUE_LIMIT)
        if normalized_key not in ALLOWED_PREFERENCE_KEYS:
            raise InvalidMemoryPreferenceError(
                "Preference key is not allowed for personalization memory."
            )
        if not cleaned_value:
            raise InvalidMemoryPreferenceError("Preference value cannot be empty.")
        if _looks_sensitive(normalized_key, cleaned_value):
            raise InvalidMemoryPreferenceError("Sensitive values cannot be stored in memory.")

        self.preferences.set(normalized_key, cleaned_value, source=source)
        row = self.store.get_preference(normalized_key)
        if row is None:
            raise RuntimeError("Preference could not be read after write.")
        return Preference(
            key=str(row["key"]),
            value=str(row["value"]),
            source=str(row["source"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def get_preference(self, key: str) -> Preference | None:
        row = self.store.get_preference(normalize_preference_key(key))
        if row is None:
            return None
        return Preference(
            key=str(row["key"]),
            value=str(row["value"]),
            source=str(row["source"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def delete_preference(self, key: str) -> bool:
        return self.store.delete_preference(normalize_preference_key(key))

    def clear_preferences(self) -> int:
        return self.store.clear_preferences()

    def record_command(
        self,
        command: str,
        *,
        source: str = "local",
        metadata: Mapping[str, Any] | None = None,
    ) -> CommandHistoryEntry | None:
        if not self.effective_enabled or not self.record_command_history:
            return None
        cleaned_command = _bounded_text(command, limit=COMMAND_TEXT_LIMIT)
        if not cleaned_command:
            return None
        return self.command_history.add(cleaned_command, source=source, metadata=metadata)

    def record_conversation_summary(
        self,
        summary: str,
        *,
        source: str = "deterministic",
        message_count: int = 0,
        metadata: Mapping[str, Any] | None = None,
    ) -> ConversationSummary | None:
        if not self.effective_enabled or not self.record_conversation_summaries:
            return None
        cleaned_summary = _bounded_text(summary, limit=SUMMARY_TEXT_LIMIT)
        if not cleaned_summary:
            return None
        return self.conversation_summaries.add(
            cleaned_summary,
            source=source,
            message_count=message_count,
            metadata=metadata,
        )

    def clear_command_history(self) -> int:
        return self.store.clear_command_history()

    def delete_conversation_summary(self, summary_id: int) -> bool:
        return self.store.delete_conversation_summary(summary_id)

    def clear_conversation_summaries(self) -> int:
        return self.store.clear_conversation_summaries()

    def clear_all_user_memory(self) -> dict[str, int]:
        return self.store.clear_all_user_memory()

    def snapshot(self, *, limit: int = 20) -> dict[str, Any]:
        safe_limit = max(1, min(int(limit), 100))
        return {
            "status": asdict(self.status()),
            "preferences": [
                _preference_view(preference) for preference in self.preferences.list_all()
            ],
            "command_history": [
                _command_view(entry) for entry in self.command_history.list_recent(limit=safe_limit)
            ],
            "conversation_summaries": [
                _summary_view(summary)
                for summary in self.conversation_summaries.list_recent(limit=safe_limit)
            ],
        }

    def build_assistant_instructions(self) -> str:
        preferences = self.preferences.list_all() if self.effective_enabled else []
        return build_personalized_instructions(
            REALTIME_SYSTEM_INSTRUCTIONS,
            preferences=preferences,
            memory_enabled=self.effective_enabled,
        )

    def close(self) -> None:
        self.store.close()


def _preference_view(preference: Preference) -> dict[str, Any]:
    return {
        "key": preference.key,
        "value_preview": content_preview(preference.value),
        "source": preference.source,
        "created_at": preference.created_at,
        "updated_at": preference.updated_at,
    }


def _command_view(entry: CommandHistoryEntry) -> dict[str, Any]:
    return {
        "id": entry.id,
        "command_preview": content_preview(entry.command),
        "created_at": entry.created_at,
        "source": entry.source,
        "metadata": entry.metadata or {},
    }


def _summary_view(summary: ConversationSummary) -> dict[str, Any]:
    return {
        "id": summary.id,
        "summary_preview": content_preview(summary.summary),
        "created_at": summary.created_at,
        "source": summary.source,
        "message_count": summary.message_count,
        "metadata": summary.metadata or {},
    }


def _bounded_text(value: str, *, limit: int) -> str:
    cleaned = sanitize_text(str(value)).strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit]


def _looks_sensitive(key: str, value: str) -> bool:
    normalized_key = normalize_preference_key(key)
    if any(part in normalized_key for part in _SENSITIVE_KEY_PARTS):
        return True
    return sanitize_text(value) != value
