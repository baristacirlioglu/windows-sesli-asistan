from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, ClassVar

import pytest

from atlas.app.config import AtlasConfig
from atlas.app.lifecycle import AtlasLifecycle
from atlas.app.orchestration import AtlasConversationOrchestrator
from atlas.audio.microphone import FakeMicrophoneInput
from atlas.audio.pipeline import AudioPipeline
from atlas.audio.speaker import FakeSpeakerOutput
from atlas.audio.wake_word import MockWakeWordProvider, WakeWordListener
from atlas.memory.service import AtlasMemory, MemoryDisabledError
from atlas.memory.sqlite_store import SQLiteStore
from atlas.realtime.client import FakeRealtimeTransport, RealtimeClient
from atlas.realtime.tool_bridge import ToolBridge
from atlas.safety.audit import AuditLogger, InMemoryAuditSink
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.policies import SafetyPolicy
from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.memory import MemoryTool
from atlas.tools.registry import ToolRegistry
from atlas.tools.schemas import ToolResult
from atlas.ui.memory import HeadlessMemoryUI


class Phase7LowRiskTool(BaseTool):
    name: ClassVar[str] = "test.phase7_low"
    description: ClassVar[str] = "Low risk Phase 7 test tool."
    risk_level: ClassVar[RiskLevel] = RiskLevel.LOW
    input_schema: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}}

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        _ = args
        return ToolResult(success=True, message="ok")


def fixed_clock() -> datetime:
    return datetime(2026, 5, 4, 12, 0, tzinfo=UTC)


def make_config(memory_path: str = ":memory:") -> AtlasConfig:
    return AtlasConfig(
        openai_api_key=None,
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        confirm_high_risk=True,
        memory_path=memory_path,
    )


def make_memory(path: str = ":memory:") -> AtlasMemory:
    return AtlasMemory(SQLiteStore(path, clock=fixed_clock))


def test_sqlite_store_migrates_legacy_memory_schema(tmp_path) -> None:
    db_path = tmp_path / "legacy.sqlite3"
    connection = sqlite3.connect(db_path)
    connection.execute("CREATE TABLE preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    connection.execute("INSERT INTO preferences (key, value) VALUES ('response_style', 'short')")
    connection.execute(
        """
        CREATE TABLE command_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            command TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        INSERT INTO command_history (command, created_at)
        VALUES ('merhaba', '2026-05-04T12:00:00Z')
        """
    )
    connection.commit()
    connection.close()

    store = SQLiteStore(db_path, clock=fixed_clock)
    store.connect()

    preference_columns = {
        row["name"] for row in store.connection.execute("PRAGMA table_info(preferences)")
    }
    history_columns = {
        row["name"] for row in store.connection.execute("PRAGMA table_info(command_history)")
    }
    migration = store.connection.execute(
        "SELECT version, name FROM schema_migrations WHERE version = 1"
    ).fetchone()

    assert store.schema_version == 1
    assert migration["name"] == "phase7_memory_schema"
    assert {"source", "created_at", "updated_at"}.issubset(preference_columns)
    assert {"source", "metadata_json"}.issubset(history_columns)
    assert store.get_preference("response_style")["value"] == "short"
    assert store.list_recent_commands()[0]["source"] == "local"
    assert store.is_memory_enabled() is True
    store.close()


def test_memory_service_writes_reads_deletes_and_respects_disable() -> None:
    memory = make_memory()

    preference = memory.set_preference("response-style", "short and practical")
    command = memory.record_command("open app token=secret-token-value", source="local")
    summary = memory.record_conversation_summary(
        "Talked about sk-testsecret123 and user preferences.",
        message_count=2,
    )

    snapshot = memory.snapshot()

    assert preference.key == "response_style"
    assert command is not None
    assert summary is not None
    assert "secret-token-value" not in snapshot["command_history"][0]["command_preview"]["preview"]
    assert (
        "sk-testsecret123"
        not in snapshot["conversation_summaries"][0]["summary_preview"]["preview"]
    )
    assert memory.delete_preference("response_style") is True
    assert memory.get_preference("response_style") is None

    status = memory.set_enabled(False)

    assert status.effective_enabled is False
    assert memory.record_command("this should not persist") is None
    with pytest.raises(MemoryDisabledError):
        memory.set_preference("preferred_language", "Turkish")

    memory.set_enabled(True)
    assert memory.record_command("after enable") is not None


def test_memory_store_supports_cross_thread_reads() -> None:
    memory = make_memory()
    results: list[bool] = []
    errors: list[str] = []

    def worker() -> None:
        try:
            results.append(memory.effective_enabled)
        except Exception as exc:  # pragma: no cover - defensive capture for assertions
            errors.append(str(exc))

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join()

    assert errors == []
    assert results == [True]


def test_memory_tool_uses_confirmation_for_delete_disable_and_masks_audit() -> None:
    memory = make_memory()
    memory.set_preference("preferred_language", "Turkish")
    memory.record_command("remember token=secret-token-value", source="local")
    ui = HeadlessMemoryUI()
    tool = MemoryTool(memory, ui=ui)
    sink = InMemoryAuditSink()
    audit_logger = AuditLogger(sink)
    manager = ConfirmationManager(audit_logger=audit_logger)
    bridge = ToolBridge(
        ToolRegistry([tool]),
        SafetyPolicy(),
        manager,
        audit_logger,
    )

    view = bridge.handle_tool_call({"name": "memory.manage", "arguments": {"action": "view"}})
    pending_delete = bridge.handle_tool_call(
        {
            "name": "memory.manage",
            "arguments": {"action": "delete_preference", "key": "preferred_language"},
        }
    )

    assert view.success is True
    assert ui.latest_view is not None
    assert pending_delete.pending_confirmation_id is not None
    assert memory.get_preference("preferred_language") is not None

    deleted = bridge.confirm_pending(pending_delete.pending_confirmation_id)
    pending_disable = bridge.handle_tool_call(
        {"name": "memory.manage", "arguments": {"action": "disable"}}
    )

    assert deleted.success is True
    assert memory.get_preference("preferred_language") is None
    assert pending_disable.pending_confirmation_id is not None

    disabled = bridge.confirm_pending(pending_disable.pending_confirmation_id)
    audit_payload = json.dumps(sink.events, sort_keys=True)

    assert disabled.success is True
    assert memory.status().effective_enabled is False
    assert ui.memory_enabled is False
    assert "secret-token-value" not in audit_payload
    assert "confirmation.pending" in audit_payload
    assert "confirmation.approved" in audit_payload


def test_preferences_feed_personalized_realtime_instructions_without_network() -> None:
    memory = make_memory()
    memory.set_preference("response_style", "short and practical")
    registry = ToolRegistry([Phase7LowRiskTool(), MemoryTool(memory)])
    transport = FakeRealtimeTransport()
    client = RealtimeClient(
        make_config(),
        registry=registry,
        tool_bridge=ToolBridge(registry, SafetyPolicy(), ConfirmationManager()),
        transport=transport,
        instructions_provider=memory.build_assistant_instructions,
    )

    client.connect()

    instructions = transport.sent_events[0]["session"]["instructions"]
    assert "You are Atlas" in instructions
    assert "Response style: short and practical" in instructions
    assert "Never use memory to bypass safety policy" in instructions
    assert transport.sent_events[0]["session"]["tools"][1]["name"] == "memory_manage"


def test_orchestrator_records_command_history_and_deterministic_summary() -> None:
    config = make_config()
    lifecycle = AtlasLifecycle()
    memory = make_memory()
    provider = MockWakeWordProvider(wake_word=config.wake_word)
    listener = WakeWordListener(config=config, provider=provider, lifecycle=lifecycle)
    registry = ToolRegistry([Phase7LowRiskTool()])
    transport = FakeRealtimeTransport()
    client = RealtimeClient(
        config,
        registry=registry,
        tool_bridge=ToolBridge(registry, SafetyPolicy(), ConfirmationManager()),
        transport=transport,
        instructions_provider=memory.build_assistant_instructions,
    )
    pipeline = AudioPipeline(
        microphone=FakeMicrophoneInput(),
        speaker=FakeSpeakerOutput(),
        realtime_sink=client,
    )
    orchestrator = AtlasConversationOrchestrator(
        config=config,
        lifecycle=lifecycle,
        wake_word_listener=listener,
        realtime_client=client,
        audio_pipeline=pipeline,
        memory=memory,
    )

    assert orchestrator.start()
    provider.trigger()
    orchestrator.handle_user_text("Merhaba Atlas")
    orchestrator.handle_realtime_event(
        {
            "type": "conversation.item.created",
            "item": {
                "role": "assistant",
                "content": [{"type": "output_text", "text": "Merhaba, hazirim."}],
            },
        }
    )
    orchestrator.close_active_session()

    commands = memory.command_history.list_recent()
    summaries = memory.conversation_summaries.list_recent()

    assert commands[0].command == "Merhaba Atlas"
    assert summaries[0].message_count == 2
    assert "last_user=Merhaba Atlas" in summaries[0].summary
    assert "last_assistant=Merhaba, hazirim." in summaries[0].summary
