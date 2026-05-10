from __future__ import annotations

import subprocess

from atlas.app.main import build_default_registry
from atlas.realtime.tool_bridge import ToolBridge
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.policies import SafetyPolicy
from atlas.safety.risk import RiskLevel
from atlas.tools.desktop_automation import (
    AppDesktopActionTool,
    DesktopAutomationTool,
    RecordingDesktopAutomationAdapter,
)
from atlas.tools.registry import ToolRegistry
from atlas.tools.schemas import ToolResult
from atlas.tools.system_control import SystemControlTool


class FakeVolumeController:
    def __init__(self) -> None:
        self.actions: list[tuple[str, int | None]] = []

    def volume_up(self, steps: int) -> None:
        self.actions.append(("volume_up", steps))

    def volume_down(self, steps: int) -> None:
        self.actions.append(("volume_down", steps))

    def toggle_mute(self) -> None:
        self.actions.append(("toggle_mute", None))

    def set_volume_percent(self, percent: int) -> None:
        self.actions.append(("set_volume_percent", percent))


class FakeBluetoothController:
    def __init__(self) -> None:
        self.calls: list[tuple[str, bool | None]] = []

    def status(self) -> ToolResult:
        self.calls.append(("status", None))
        return ToolResult(
            success=True,
            message="Bluetooth durumu okundu.",
            data={"tool_name": "system.control", "action": "bluetooth_status"},
        )

    def set_enabled(self, enabled: bool) -> ToolResult:
        self.calls.append(("set_enabled", enabled))
        return ToolResult(
            success=True,
            message="Bluetooth acildi." if enabled else "Bluetooth kapatildi.",
            data={
                "tool_name": "system.control",
                "action": "bluetooth_on" if enabled else "bluetooth_off",
                "enabled": enabled,
            },
        )


def test_system_control_volume_actions_are_typed_and_fake_first() -> None:
    volume = FakeVolumeController()
    opened: list[str] = []
    tool = SystemControlTool(
        volume_controller=volume,
        bluetooth_controller=FakeBluetoothController(),
        settings_opener=lambda uri: opened.append(uri),
    )

    up = tool.run({"action": "volume_up", "steps": 3})
    set_result = tool.run({"action": "set_volume", "percent": 80})
    bluetooth_settings = tool.run({"action": "open_bluetooth_settings"})

    assert up.success
    assert set_result.success
    assert bluetooth_settings.success
    assert volume.actions == [("volume_up", 3), ("set_volume_percent", 80)]
    assert opened == ["ms-settings:bluetooth"]
    assert tool.get_risk_level({"action": "volume_up"}) is RiskLevel.MEDIUM


def test_bluetooth_power_changes_require_confirmation_before_fake_runner_runs() -> None:
    bluetooth = FakeBluetoothController()
    tool = SystemControlTool(
        volume_controller=FakeVolumeController(),
        bluetooth_controller=bluetooth,
        settings_opener=lambda uri: None,
    )
    bridge = ToolBridge(ToolRegistry([tool]), SafetyPolicy(), ConfirmationManager())

    pending = bridge.handle_tool_call(
        {"name": "system.control", "arguments": {"action": "bluetooth_off"}}
    )

    assert pending.pending_confirmation_id is not None
    assert bluetooth.calls == []

    confirmed = bridge.confirm_pending(pending.pending_confirmation_id)

    assert confirmed.success
    assert bluetooth.calls == [("set_enabled", False)]
    assert confirmed.data["confirmation_status"] == "approved"


def test_desktop_automation_requires_confirmation_and_can_close_active_tab() -> None:
    adapter = RecordingDesktopAutomationAdapter()
    tool = DesktopAutomationTool(adapter=adapter)
    bridge = ToolBridge(ToolRegistry([tool]), SafetyPolicy(), ConfirmationManager())

    pending = bridge.handle_tool_call(
        {"name": "desktop.automation", "arguments": {"action": "close_active_tab"}}
    )

    assert pending.pending_confirmation_id is not None
    assert adapter.actions == []

    confirmed = bridge.confirm_pending(pending.pending_confirmation_id)

    assert confirmed.success
    assert adapter.actions == [("hotkey", ("ctrl", "w"))]
    assert confirmed.data["tool_name"] == "desktop.automation"


def test_desktop_automation_click_and_type_are_fake_first() -> None:
    adapter = RecordingDesktopAutomationAdapter()
    tool = DesktopAutomationTool(adapter=adapter)

    click = tool.run({"action": "double_click", "x": 120, "y": 240, "app_hint": "chrome"})
    typed = tool.run({"action": "type_text", "text": "atlas search"})

    assert click.success
    assert typed.success
    assert adapter.actions == [
        ("click", {"x": 120, "y": 240, "button": "left", "clicks": 2}),
        ("type_text", "atlas search"),
    ]


def test_app_desktop_action_maps_chrome_search_and_whatsapp_search() -> None:
    adapter = RecordingDesktopAutomationAdapter()
    tool = AppDesktopActionTool(adapter=adapter)

    chrome = tool.run({"app": "chrome", "action": "search_or_open", "text": "atlas ai"})
    whatsapp = tool.run({"app": "whatsapp", "action": "search_chat", "text": "Baris"})

    assert chrome.success
    assert whatsapp.success
    assert adapter.actions == [
        ("hotkey", ("ctrl", "l")),
        ("type_text", "atlas ai"),
        ("press_key", "enter"),
        ("hotkey", ("ctrl", "f")),
        ("type_text", "Baris"),
    ]


def test_app_desktop_action_maps_spotify_media_keys() -> None:
    adapter = RecordingDesktopAutomationAdapter()
    tool = AppDesktopActionTool(adapter=adapter)

    result = tool.run({"app": "spotify", "action": "next_track"})

    assert result.success
    assert adapter.actions == [("press_key", "media_next")]


def test_default_registry_includes_phase22_computer_control_tools() -> None:
    schemas = {schema["name"]: schema for schema in build_default_registry().realtime_schemas()}

    assert "system_control" in schemas
    assert "desktop_automation" in schemas
    assert "app_desktop_action" in schemas


def test_system_control_bluetooth_status_runner_is_allowlisted() -> None:
    commands: list[tuple[str, ...]] = []

    def runner(command: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, stdout='{"Status":"OK"}', stderr="")

    tool = SystemControlTool(
        volume_controller=FakeVolumeController(),
        bluetooth_controller=None,
        settings_opener=lambda uri: None,
    )
    tool._bluetooth = tool._bluetooth.__class__(runner=runner)  # type: ignore[attr-defined]

    result = tool.run({"action": "bluetooth_status"})

    assert result.success
    assert commands
    assert commands[0][:4] == ("powershell", "-NoProfile", "-ExecutionPolicy", "Bypass")
