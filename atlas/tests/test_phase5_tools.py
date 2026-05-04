from __future__ import annotations

from pathlib import Path

from atlas.realtime.tool_bridge import ToolBridge
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.policies import SafetyPolicy
from atlas.safety.risk import RiskLevel
from atlas.tools.filesystem import FileSystemTool
from atlas.tools.powershell import PowerShellTool
from atlas.tools.registry import ToolRegistry
from atlas.tools.screen import ScreenTool
from atlas.tools.whatsapp import WhatsAppTool
from atlas.tools.youtube import YouTubeTool


def test_phase5_tool_schemas_and_risk_levels_are_explicit() -> None:
    registry = ToolRegistry(
        [
            YouTubeTool(opener=lambda url: True),
            WhatsAppTool(),
            FileSystemTool(opener=lambda path: True),
            PowerShellTool(),
            ScreenTool(),
        ]
    )

    schemas = {schema["name"]: schema for schema in registry.realtime_schemas()}

    assert schemas["youtube_search"]["parameters"]["properties"]["action"]["enum"] == [
        "search",
        "play_video",
    ]
    assert schemas["whatsapp_message"]["parameters"]["properties"]["action"]["enum"] == [
        "draft_message",
        "send_message",
    ]
    assert schemas["powershell_disabled"]["parameters"]["additionalProperties"] is False
    assert WhatsAppTool().get_risk_level({"action": "send_message"}) is RiskLevel.HIGH
    assert ScreenTool().get_risk_level({"action": "type_text"}) is RiskLevel.HIGH
    assert PowerShellTool().risk_level is RiskLevel.HIGH


def test_youtube_search_opens_results_url() -> None:
    opened: list[str] = []
    tool = YouTubeTool(opener=lambda url: opened.append(url) or True)

    result = tool.run({"query": "atlas assistant demo"})

    assert result.success
    assert opened == ["https://www.youtube.com/results?search_query=atlas+assistant+demo"]
    assert result.data["action"] == "search"
    assert result.data["mode"] == "results"


def test_youtube_play_video_accepts_video_id_and_rejects_external_url() -> None:
    opened: list[str] = []
    tool = YouTubeTool(opener=lambda url: opened.append(url) or True)

    video_result = tool.run({"action": "play_video", "video_id": "dQw4w9WgXcQ"})
    external_result = tool.run({"action": "play_video", "url": "https://example.com/watch?v=x"})

    assert video_result.success
    assert opened == ["https://www.youtube.com/watch?v=dQw4w9WgXcQ"]
    assert video_result.data["mode"] == "watch"
    assert not external_result.success
    assert external_result.data["opened"] is False


def test_filesystem_open_folder_allows_existing_home_folder(tmp_path: Path) -> None:
    home = tmp_path / "home"
    documents = home / "Documents"
    documents.mkdir(parents=True)
    opened: list[Path] = []
    tool = FileSystemTool(home_root=home, opener=lambda path: opened.append(path) or True)

    result = tool.run({"path": "documents"})

    assert result.success
    assert opened == [documents.resolve()]
    assert result.data["policy"] == "user_home_existing_directories_only"
    assert result.data["destructive_actions_enabled"] is False


def test_filesystem_open_folder_rejects_outside_home_and_files(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    file_path = home / "note.txt"
    file_path.write_text("hello", encoding="utf-8")
    tool = FileSystemTool(home_root=home, opener=lambda path: True)

    outside_result = tool.run({"path": str(outside)})
    file_result = tool.run({"path": "note.txt"})

    assert not outside_result.success
    assert outside_result.error == "Folder path must stay inside the user's home directory."
    assert not file_result.success
    assert file_result.error == "Path must be an existing folder."


def test_whatsapp_draft_is_medium_risk_and_does_not_send() -> None:
    tool = WhatsAppTool()

    result = tool.run(
        {
            "action": "draft_message",
            "recipient": "+90 555 111 2233",
            "message": "Merhaba Atlas",
        }
    )

    assert tool.get_risk_level({"action": "draft_message"}) is RiskLevel.MEDIUM
    assert result.success
    assert result.data["draft_created"] is True
    assert result.data["sent"] is False
    assert result.data["real_send_enabled"] is False
    assert result.data["draft_url"].startswith("https://wa.me/905551112233?")
    assert "Merhaba" not in result.data["draft_url"]
    assert result.data["draft_url_contains_message"] is False


def test_whatsapp_send_requires_confirmation_and_stays_disabled_after_confirmation() -> None:
    confirmation_manager = ConfirmationManager()
    bridge = ToolBridge(
        ToolRegistry([WhatsAppTool()]),
        SafetyPolicy(),
        confirmation_manager,
    )

    pending = bridge.handle_tool_call(
        {
            "name": "whatsapp.message",
            "arguments": {
                "action": "send_message",
                "recipient": "+90 555 111 2233",
                "message": "Merhaba Atlas",
            },
        }
    )

    assert not pending.success
    assert pending.pending_confirmation_id is not None
    assert confirmation_manager.list_pending()[0].risk_level is RiskLevel.HIGH

    confirmed = bridge.confirm_pending(pending.pending_confirmation_id)

    assert not confirmed.success
    assert confirmed.error == "send_message remains disabled even after confirmation."
    assert confirmed.data["sent"] is False
    assert confirmed.data["real_send_enabled"] is False


def test_powershell_tool_requires_high_risk_confirmation_and_never_executes() -> None:
    confirmation_manager = ConfirmationManager()
    bridge = ToolBridge(
        ToolRegistry([PowerShellTool()]),
        SafetyPolicy(),
        confirmation_manager,
    )

    pending = bridge.handle_tool_call(
        {"name": "powershell.disabled", "arguments": {"command": "Get-Date"}}
    )

    assert not pending.success
    assert pending.pending_confirmation_id is not None
    assert confirmation_manager.list_pending()[0].risk_level is RiskLevel.HIGH

    confirmed = bridge.confirm_pending(pending.pending_confirmation_id)

    assert not confirmed.success
    assert confirmed.data["execution_enabled"] is False
    assert confirmed.data["allowlist_required"] is True
    assert confirmed.data["enabled_command_ids"] == []


def test_screen_placeholder_keeps_control_actions_high_risk_and_disabled() -> None:
    tool = ScreenTool()

    passive = tool.run({"action": "screenshot"})

    assert tool.get_risk_level({"action": "screenshot"}) is RiskLevel.MEDIUM
    assert tool.get_risk_level({"action": "click"}) is RiskLevel.HIGH
    assert not passive.success
    assert passive.data["real_screen_access_enabled"] is False
    assert passive.data["implemented"] is False
