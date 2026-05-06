"""Phase 16 tool capability and safety tests.

All tests are fake-first: no real desktop automation, no real WhatsApp send,
no real PowerShell execution, no real screen control, no real network or OpenAI API.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, ClassVar

from atlas.realtime.tool_bridge import ToolBridge, build_tool_result_event
from atlas.safety.audit import AuditLogger, InMemoryAuditSink
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.masking import MASKED_VALUE
from atlas.safety.policies import SafetyPolicy
from atlas.safety.risk import RiskLevel
from atlas.tools.app_launcher import AppLauncherTool
from atlas.tools.base import BaseTool
from atlas.tools.browser import BrowserTool
from atlas.tools.filesystem import FileSystemTool
from atlas.tools.powershell import PowerShellTool
from atlas.tools.registry import ToolRegistry
from atlas.tools.schemas import ToolResult
from atlas.tools.screen import ScreenTool
from atlas.tools.whatsapp import WhatsAppTool
from atlas.tools.youtube import YouTubeTool

# ─── App launcher alias normalization / discovery ────────────────────────────


def test_app_launcher_turkish_alias_chrome() -> None:
    """Turkish command 'Chrome'u aç' should resolve to chrome."""
    launched: list[tuple[str, ...]] = []
    tool = AppLauncherTool(
        launcher=lambda cmd: launched.append(tuple(cmd)),
    )
    result = tool.run({"app": "Chrome'u ac"})
    assert result.success
    assert result.data["launched"] is True
    assert "aciliyor" in result.message.casefold()


def test_app_launcher_spotify_turkish_alias() -> None:
    launched: list[tuple[str, ...]] = []
    tool = AppLauncherTool(
        launcher=lambda cmd: launched.append(tuple(cmd)),
    )
    result = tool.run({"app": "Spotify ac"})
    assert result.success
    assert result.data["launched"] is True


def test_app_launcher_not_found_natural_message() -> None:
    tool = AppLauncherTool(
        launcher=lambda cmd: None,
        discoverer=lambda _: None,
    )
    result = tool.run({"app": "UnknownApp123"})
    assert not result.success
    assert "bulunamadi" in result.message


def test_app_launcher_missing_app_name_natural_message() -> None:
    tool = AppLauncherTool(launcher=lambda cmd: None)
    result = tool.run({"app": ""})
    assert not result.success
    assert "istiyorsun" in result.message.casefold() or "gerekiyor" in result.message.casefold()


def test_app_launcher_display_name_strips_verb_suffix() -> None:
    launched: list[tuple[str, ...]] = []
    tool = AppLauncherTool(
        launcher=lambda cmd: launched.append(tuple(cmd)),
    )
    result = tool.run({"app": "Chrome'u ac"})
    assert result.success
    # Display name should not contain "ac" verb
    assert "'u ac" not in result.message


# ─── Browser unsafe URL rejection + natural success result ───────────────────


def test_browser_rejects_file_url_with_natural_message() -> None:
    tool = BrowserTool(opener=lambda url: True)
    result = tool.run({"url": "file:///etc/passwd"})
    assert not result.success
    assert "http" in result.message.casefold() or "desteklen" in result.message.casefold()


def test_browser_rejects_credentials_url_with_natural_message() -> None:
    tool = BrowserTool(opener=lambda url: True)
    result = tool.run({"url": "https://user:pass@example.com"})
    assert not result.success
    assert "reddedilir" in result.message or "credential" in result.message.casefold()


def test_browser_rejects_control_chars_with_natural_message() -> None:
    tool = BrowserTool(opener=lambda url: True)
    result = tool.run({"url": "https://example.com/path\x00"})
    assert not result.success
    assert "karakter" in result.message.casefold() or "guvenli" in result.message.casefold()


def test_browser_rejects_whitespace_url_with_natural_message() -> None:
    tool = BrowserTool(opener=lambda url: True)
    result = tool.run({"url": "https://example .com"})
    assert not result.success
    assert "bosluk" in result.message.casefold() or "whitespace" in result.message.casefold()


def test_browser_rejects_empty_url_with_natural_message() -> None:
    tool = BrowserTool(opener=lambda url: True)
    result = tool.run({"url": ""})
    assert not result.success
    assert "belirt" in result.message.casefold() or "gerekiyor" in result.message.casefold()


def test_browser_success_shows_host_in_message() -> None:
    opened: list[str] = []
    tool = BrowserTool(opener=lambda url: opened.append(url) or True)
    result = tool.run({"url": "https://www.google.com/search?q=atlas"})
    assert result.success
    assert "google.com" in result.message.casefold()
    assert "tarayici" in result.message.casefold() or "aciliyor" in result.message.casefold()


def test_browser_validates_only_http_https() -> None:
    tool = BrowserTool(opener=lambda url: True)
    ftp = tool.run({"url": "ftp://files.example.com/data"})
    assert not ftp.success
    assert ftp.data["policy"] == "http_https_default_browser_only"


# ─── YouTube search/play_video canonical behavior ───────────────────────────


def test_youtube_search_natural_result_message() -> None:
    opened: list[str] = []
    tool = YouTubeTool(opener=lambda url: opened.append(url) or True)
    result = tool.run({"query": "atlas demo"})
    assert result.success
    assert "atlas demo" in result.message
    assert result.data["mode"] == "results"


def test_youtube_play_video_canonical_watch_url() -> None:
    opened: list[str] = []
    tool = YouTubeTool(opener=lambda url: opened.append(url) or True)
    result = tool.run({"action": "play_video", "video_id": "dQw4w9WgXcQ"})
    assert result.success
    assert opened == ["https://www.youtube.com/watch?v=dQw4w9WgXcQ"]
    assert result.data["mode"] == "watch"


def test_youtube_play_video_from_youtube_url() -> None:
    opened: list[str] = []
    tool = YouTubeTool(opener=lambda url: opened.append(url) or True)
    result = tool.run(
        {"action": "play_video", "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}
    )
    assert result.success
    assert opened == ["https://www.youtube.com/watch?v=dQw4w9WgXcQ"]


def test_youtube_play_video_from_youtu_be_url() -> None:
    opened: list[str] = []
    tool = YouTubeTool(opener=lambda url: opened.append(url) or True)
    result = tool.run({"action": "play_video", "url": "https://youtu.be/dQw4w9WgXcQ"})
    assert result.success
    assert opened == ["https://www.youtube.com/watch?v=dQw4w9WgXcQ"]


def test_youtube_rejects_external_url() -> None:
    tool = YouTubeTool(opener=lambda url: True)
    result = tool.run({"action": "play_video", "url": "https://example.com/watch?v=x"})
    assert not result.success


def test_youtube_rejects_invalid_video_id() -> None:
    tool = YouTubeTool(opener=lambda url: True)
    result = tool.run({"action": "play_video", "video_id": "short"})
    assert not result.success


# ─── Filesystem alias / home-only policy ─────────────────────────────────────


def test_filesystem_home_alias(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    opened: list[Path] = []
    tool = FileSystemTool(home_root=home, opener=lambda p: opened.append(p) or True)
    result = tool.run({"path": "home"})
    assert result.success
    assert opened == [home.resolve()]
    assert "aciliyor" in result.message.casefold()


def test_filesystem_ev_alias(tmp_path: Path) -> None:
    """Turkish 'ev' alias should resolve to home directory."""
    home = tmp_path / "home"
    home.mkdir()
    opened: list[Path] = []
    tool = FileSystemTool(home_root=home, opener=lambda p: opened.append(p) or True)
    result = tool.run({"path": "ev"})
    assert result.success
    assert opened == [home.resolve()]


def test_filesystem_pictures_alias(tmp_path: Path) -> None:
    home = tmp_path / "home"
    pictures = home / "Pictures"
    pictures.mkdir(parents=True)
    opened: list[Path] = []
    tool = FileSystemTool(home_root=home, opener=lambda p: opened.append(p) or True)
    result = tool.run({"path": "resimler"})
    # Pictures exists, not Resimler, but fallback order should find Pictures
    assert result.success
    assert opened == [pictures.resolve()]


def test_filesystem_rejects_outside_home_with_natural_message(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    tool = FileSystemTool(home_root=home, opener=lambda p: True)
    result = tool.run({"path": str(outside)})
    assert not result.success
    assert "ev" in result.message.casefold() or "home" in result.message.casefold()


def test_filesystem_rejects_file_with_natural_message(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    file = home / "note.txt"
    file.write_text("hello")
    tool = FileSystemTool(home_root=home, opener=lambda p: True)
    result = tool.run({"path": "note.txt"})
    assert not result.success
    assert "klasor" in result.message.casefold() or "degil" in result.message.casefold()


def test_filesystem_empty_path_natural_message() -> None:
    tool = FileSystemTool(opener=lambda p: True)
    result = tool.run({"path": ""})
    assert not result.success
    assert "klasor" in result.message.casefold() or "istiyorsun" in result.message.casefold()


def test_filesystem_destructive_actions_not_enabled(tmp_path: Path) -> None:
    home = tmp_path / "home"
    docs = home / "Documents"
    docs.mkdir(parents=True)
    tool = FileSystemTool(home_root=home, opener=lambda p: True)
    result = tool.run({"path": "documents"})
    assert result.success
    assert result.data["destructive_actions_enabled"] is False


# ─── WhatsApp draft / send disabled behavior ─────────────────────────────────


def test_whatsapp_draft_natural_message() -> None:
    tool = WhatsAppTool()
    result = tool.run(
        {
            "action": "draft_message",
            "recipient": "+90 555 111 2233",
            "message": "Merhaba Atlas",
        }
    )
    assert result.success
    assert "taslak" in result.message.casefold() or "gonderilmedi" in result.message.casefold()
    assert result.data["draft_url_contains_message"] is False
    assert result.data["sent"] is False
    assert result.data["real_send_enabled"] is False


def test_whatsapp_draft_url_does_not_leak_message() -> None:
    tool = WhatsAppTool()
    result = tool.run(
        {
            "action": "draft_message",
            "recipient": "+90 555 111 2233",
            "message": "Gizli mesaj icerigi",
        }
    )
    assert result.success
    assert "Gizli" not in result.data["draft_url"]
    assert result.data["draft_url_contains_message"] is False


def test_whatsapp_send_disabled_natural_message() -> None:
    tool = WhatsAppTool()
    result = tool.run(
        {
            "action": "send_message",
            "recipient": "+90 555 111 2233",
            "message": "test",
        }
    )
    assert not result.success
    assert "aktif degil" in result.message.casefold() or "disabled" in result.message.casefold()
    assert result.data["sent"] is False
    assert result.data["real_send_enabled"] is False


def test_whatsapp_send_stays_disabled_after_confirmation() -> None:
    manager = ConfirmationManager()
    bridge = ToolBridge(
        ToolRegistry([WhatsAppTool()]),
        SafetyPolicy(),
        manager,
    )
    pending = bridge.handle_tool_call(
        {
            "name": "whatsapp.message",
            "arguments": {
                "action": "send_message",
                "recipient": "+90 555 111 2233",
                "message": "test",
            },
        }
    )
    assert pending.pending_confirmation_id is not None
    confirmed = bridge.confirm_pending(pending.pending_confirmation_id)
    assert not confirmed.success
    assert confirmed.data["sent"] is False
    assert confirmed.data["real_send_enabled"] is False


def test_whatsapp_message_preview_length_truncated() -> None:
    tool = WhatsAppTool()
    long_msg = "A" * 200
    result = tool.run(
        {
            "action": "draft_message",
            "recipient": "+90 555 111 2233",
            "message": long_msg,
        }
    )
    assert result.success
    assert result.data["message_length"] == 200
    assert len(result.data["message_preview"]) < 200


# ─── Screen passive / control risk boundary ──────────────────────────────────


def test_screen_passive_is_medium_risk_and_explains_no_access() -> None:
    tool = ScreenTool()
    assert tool.get_risk_level({"action": "screenshot"}) is RiskLevel.MEDIUM
    result = tool.run({"action": "screenshot"})
    assert not result.success
    assert result.data["real_screen_access_enabled"] is False
    assert "aktif degil" in result.message.casefold() or "yok" in result.message.casefold()


def test_screen_control_is_high_risk_and_clearly_disabled() -> None:
    tool = ScreenTool()
    assert tool.get_risk_level({"action": "click"}) is RiskLevel.HIGH
    assert tool.get_risk_level({"action": "type_text"}) is RiskLevel.HIGH
    assert tool.get_risk_level({"action": "hotkey"}) is RiskLevel.HIGH
    result = tool.run({"action": "click"})
    assert not result.success
    assert result.data["real_screen_access_enabled"] is False
    assert result.data["requires_confirmation_for_control"] is True
    assert "risk" in result.message.casefold() or "kontrol" in result.message.casefold()


def test_screen_describe_screen_passive_no_access() -> None:
    tool = ScreenTool()
    result = tool.run({"action": "describe_screen"})
    assert not result.success
    assert result.data["implemented"] is False
    assert result.data["real_screen_access_enabled"] is False


# ─── PowerShell disabled / allowlist contract ────────────────────────────────


def test_powershell_disabled_natural_message() -> None:
    tool = PowerShellTool()
    result = tool.run({"command": "Get-Date"})
    assert not result.success
    assert "devre disi" in result.message.casefold() or "disabled" in result.message.casefold()
    assert result.data["execution_enabled"] is False
    assert result.data["allowlist_required"] is True
    assert result.data["arbitrary_execution_blocked"] is True


def test_powershell_requires_high_risk_confirmation() -> None:
    manager = ConfirmationManager()
    bridge = ToolBridge(
        ToolRegistry([PowerShellTool()]),
        SafetyPolicy(),
        manager,
    )
    pending = bridge.handle_tool_call(
        {
            "name": "powershell.disabled",
            "arguments": {"command": "Get-Process"},
        }
    )
    assert pending.pending_confirmation_id is not None
    assert manager.list_pending()[0].risk_level is RiskLevel.HIGH
    confirmed = bridge.confirm_pending(pending.pending_confirmation_id)
    assert not confirmed.success
    assert confirmed.data["execution_enabled"] is False
    assert confirmed.data["enabled_command_ids"] == []


# ─── HIGH risk confirmation: no mutation without confirmation ────────────────


def test_high_risk_no_mutation_without_confirmation() -> None:
    """HIGH risk tool must not run until confirmation is approved."""

    class MutatingTool(BaseTool):
        name: ClassVar[str] = "test.mutator"
        description: ClassVar[str] = "Test mutator."
        risk_level: ClassVar[RiskLevel] = RiskLevel.HIGH
        input_schema: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}}

        def __init__(self) -> None:
            self.executed = False

        def run(self, args: Mapping[str, Any]) -> ToolResult:
            self.executed = True
            return ToolResult(success=True, message="mutated")

    tool = MutatingTool()
    sink = InMemoryAuditSink()
    audit_logger = AuditLogger(sink)
    manager = ConfirmationManager(audit_logger=audit_logger)
    bridge = ToolBridge(ToolRegistry([tool]), SafetyPolicy(), manager, audit_logger)

    pending = bridge.handle_tool_call({"name": "test.mutator", "arguments": {}})
    assert not tool.executed
    assert pending.pending_confirmation_id is not None

    # Without confirmation, tool should not execute
    assert not tool.executed

    # After confirmation, tool should execute
    confirmed = bridge.confirm_pending(pending.pending_confirmation_id)
    assert tool.executed
    assert confirmed.success


# ─── ToolResult masking and preview/length/truncated behavior ────────────────


def test_tool_result_masks_secrets_in_event() -> None:
    result = ToolResult(
        success=True,
        message="Draft created with sk-test123456",
        data={
            "api_key": "sk-secretkey123",
            "message": "This is a user message that should be previewed",
            "tool_name": "test",
        },
    )
    event = build_tool_result_event("call-1", result)
    output = json.loads(event["item"]["output"])
    payload_str = json.dumps(output, sort_keys=True)

    assert "sk-secretkey123" not in payload_str
    assert "sk-test123456" not in payload_str
    assert output["data"]["api_key"] == MASKED_VALUE
    assert output["data"]["message"]["length"] == 47
    assert output["data"]["message"]["truncated"] is True


def test_tool_result_preserves_safe_data_fields() -> None:
    result = ToolResult(
        success=True,
        message="OK",
        data={
            "tool_name": "test",
            "opened": True,
            "count": 42,
        },
    )
    event = build_tool_result_event("call-2", result)
    output = json.loads(event["item"]["output"])
    assert output["data"]["tool_name"] == "test"
    assert output["data"]["opened"] is True
    assert output["data"]["count"] == 42


def test_draft_url_masking_in_tool_result() -> None:
    result = ToolResult(
        success=True,
        message="draft ok",
        data={
            "draft_url": "https://wa.me/905551112233?text=secret+message",
            "tool_name": "whatsapp.message",
        },
    )
    event = build_tool_result_event("call-3", result)
    output = json.loads(event["item"]["output"])
    payload = json.dumps(output, sort_keys=True)
    # text parameter in URL should be masked by content masking
    assert "secret+message" not in payload
