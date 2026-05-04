from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class SQLiteStore:
    def __init__(
        self,
        path: str | Path = "atlas_memory.sqlite3",
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.path = Path(path)
        self.connection: sqlite3.Connection | None = None
        self.clock = clock or (lambda: datetime.now(UTC))

    def connect(self) -> sqlite3.Connection:
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self._migrate()
        return self.connection

    def close(self) -> None:
        if self.connection:
            self.connection.close()
            self.connection = None

    @property
    def schema_version(self) -> int:
        connection = self._require_connection()
        row = connection.execute("PRAGMA user_version").fetchone()
        return int(row[0]) if row else 0

    def is_memory_enabled(self) -> bool:
        connection = self._require_connection()
        row = connection.execute("SELECT enabled FROM memory_settings WHERE id = 1").fetchone()
        return bool(row["enabled"]) if row else True

    def set_memory_enabled(self, enabled: bool) -> None:
        connection = self._require_connection()
        now = self._now_iso()
        with connection:
            connection.execute(
                """
                INSERT INTO memory_settings (id, enabled, updated_at)
                VALUES (1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    enabled = excluded.enabled,
                    updated_at = excluded.updated_at
                """,
                (1 if enabled else 0, now),
            )

    def set_preference(self, key: str, value: str, *, source: str = "user") -> None:
        connection = self._require_connection()
        now = self._now_iso()
        with connection:
            connection.execute(
                """
                INSERT INTO preferences (key, value, source, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    source = excluded.source,
                    updated_at = excluded.updated_at
                """,
                (key, value, source, now, now),
            )

    def get_preference(self, key: str) -> sqlite3.Row | None:
        connection = self._require_connection()
        return connection.execute(
            """
            SELECT key, value, source, created_at, updated_at
            FROM preferences
            WHERE key = ?
            """,
            (key,),
        ).fetchone()

    def list_preferences(self) -> list[sqlite3.Row]:
        connection = self._require_connection()
        return list(
            connection.execute(
                """
                SELECT key, value, source, created_at, updated_at
                FROM preferences
                ORDER BY key ASC
                """
            ).fetchall()
        )

    def delete_preference(self, key: str) -> bool:
        connection = self._require_connection()
        with connection:
            cursor = connection.execute("DELETE FROM preferences WHERE key = ?", (key,))
        return cursor.rowcount > 0

    def clear_preferences(self) -> int:
        return self._delete_all_rows("preferences")

    def add_command(
        self,
        command: str,
        *,
        source: str = "local",
        metadata: Mapping[str, Any] | None = None,
    ) -> sqlite3.Row:
        connection = self._require_connection()
        now = self._now_iso()
        with connection:
            cursor = connection.execute(
                """
                INSERT INTO command_history (command, created_at, source, metadata_json)
                VALUES (?, ?, ?, ?)
                """,
                (command, now, source, _json_object(metadata)),
            )
            entry_id = int(cursor.lastrowid)
        row = connection.execute(
            """
            SELECT id, command, created_at, source, metadata_json
            FROM command_history
            WHERE id = ?
            """,
            (entry_id,),
        ).fetchone()
        if row is None:
            raise RuntimeError("Inserted command history row could not be read.")
        return row

    def list_recent_commands(self, limit: int = 20) -> list[sqlite3.Row]:
        connection = self._require_connection()
        safe_limit = _safe_limit(limit)
        return list(
            connection.execute(
                """
                SELECT id, command, created_at, source, metadata_json
                FROM command_history
                ORDER BY id DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        )

    def clear_command_history(self) -> int:
        return self._delete_all_rows("command_history")

    def add_conversation_summary(
        self,
        summary: str,
        *,
        source: str = "deterministic",
        message_count: int = 0,
        metadata: Mapping[str, Any] | None = None,
    ) -> sqlite3.Row:
        connection = self._require_connection()
        now = self._now_iso()
        with connection:
            cursor = connection.execute(
                """
                INSERT INTO conversation_summaries
                    (summary, created_at, source, message_count, metadata_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (summary, now, source, message_count, _json_object(metadata)),
            )
            summary_id = int(cursor.lastrowid)
        row = connection.execute(
            """
            SELECT id, summary, created_at, source, message_count, metadata_json
            FROM conversation_summaries
            WHERE id = ?
            """,
            (summary_id,),
        ).fetchone()
        if row is None:
            raise RuntimeError("Inserted conversation summary row could not be read.")
        return row

    def list_conversation_summaries(self, limit: int = 20) -> list[sqlite3.Row]:
        connection = self._require_connection()
        safe_limit = _safe_limit(limit)
        return list(
            connection.execute(
                """
                SELECT id, summary, created_at, source, message_count, metadata_json
                FROM conversation_summaries
                ORDER BY id DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        )

    def delete_conversation_summary(self, summary_id: int) -> bool:
        connection = self._require_connection()
        with connection:
            cursor = connection.execute(
                "DELETE FROM conversation_summaries WHERE id = ?",
                (summary_id,),
            )
        return cursor.rowcount > 0

    def clear_conversation_summaries(self) -> int:
        return self._delete_all_rows("conversation_summaries")

    def clear_all_user_memory(self) -> dict[str, int]:
        return {
            "preferences": self.clear_preferences(),
            "command_history": self.clear_command_history(),
            "conversation_summaries": self.clear_conversation_summaries(),
        }

    def _migrate(self) -> None:
        connection = self._require_connection()
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )
        applied_versions = {
            int(row["version"])
            for row in connection.execute("SELECT version FROM schema_migrations").fetchall()
        }

        migrations: tuple[tuple[int, str, Callable[[sqlite3.Connection], None]], ...] = (
            (1, "phase7_memory_schema", _migration_001_phase7_memory_schema),
        )
        for version, name, migration in migrations:
            if version in applied_versions:
                continue
            with connection:
                migration(connection)
                connection.execute(
                    "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                    (version, name, self._now_iso()),
                )
                connection.execute(f"PRAGMA user_version = {version}")

    def _delete_all_rows(self, table_name: str) -> int:
        connection = self._require_connection()
        with connection:
            count = connection.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
            connection.execute(f"DELETE FROM {table_name}")
        return int(count)

    def _require_connection(self) -> sqlite3.Connection:
        if not self.connection:
            raise RuntimeError("SQLite connection is not open.")
        return self.connection

    def _now_iso(self) -> str:
        value = self.clock()
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _migration_001_phase7_memory_schema(connection: sqlite3.Connection) -> None:
    now = _utc_now_iso()
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS memory_settings (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            enabled INTEGER NOT NULL DEFAULT 1,
            updated_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        INSERT OR IGNORE INTO memory_settings (id, enabled, updated_at)
        VALUES (1, 1, ?)
        """,
        (now,),
    )
    connection.execute(
        """
            CREATE TABLE IF NOT EXISTS preferences (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                source TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
    )
    _ensure_column(connection, "preferences", "source", "TEXT NOT NULL DEFAULT 'user'")
    _ensure_column(connection, "preferences", "created_at", f"TEXT NOT NULL DEFAULT '{now}'")
    _ensure_column(connection, "preferences", "updated_at", f"TEXT NOT NULL DEFAULT '{now}'")

    connection.execute(
        """
            CREATE TABLE IF NOT EXISTS command_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                command TEXT NOT NULL,
                created_at TEXT NOT NULL,
                source TEXT NOT NULL,
                metadata_json TEXT NOT NULL DEFAULT '{}'
            )
            """
    )
    _ensure_column(connection, "command_history", "source", "TEXT NOT NULL DEFAULT 'local'")
    _ensure_column(
        connection,
        "command_history",
        "metadata_json",
        "TEXT NOT NULL DEFAULT '{}'",
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS conversation_summaries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            summary TEXT NOT NULL,
            created_at TEXT NOT NULL,
            source TEXT NOT NULL,
            message_count INTEGER NOT NULL DEFAULT 0,
            metadata_json TEXT NOT NULL DEFAULT '{}'
        )
        """
    )


def _ensure_column(
    connection: sqlite3.Connection,
    table_name: str,
    column_name: str,
    column_definition: str,
) -> None:
    existing_columns = {
        str(row["name"])
        for row in connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    }
    if column_name not in existing_columns:
        connection.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_definition}")


def _json_object(value: Mapping[str, Any] | None) -> str:
    return json.dumps(dict(value or {}), sort_keys=True)


def _safe_limit(limit: int) -> int:
    return max(1, min(int(limit), 100))
