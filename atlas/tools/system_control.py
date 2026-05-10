from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Mapping, Sequence
from typing import Any, ClassVar, Protocol

from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult

SettingsOpener = Callable[[str], None]
CommandRunner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]

VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
KEYEVENTF_KEYUP = 0x0002


class VolumeController(Protocol):
    def volume_up(self, steps: int) -> None:
        raise NotImplementedError

    def volume_down(self, steps: int) -> None:
        raise NotImplementedError

    def toggle_mute(self) -> None:
        raise NotImplementedError

    def set_volume_percent(self, percent: int) -> None:
        raise NotImplementedError


class BluetoothController(Protocol):
    def status(self) -> ToolResult:
        raise NotImplementedError

    def set_enabled(self, enabled: bool) -> ToolResult:
        raise NotImplementedError


class WindowsMediaKeyVolumeController:
    """Control Windows volume through media virtual keys.

    Windows exposes hardware-like volume keys. Absolute set is approximate:
    it first sends enough volume-down steps to reach the floor, then steps up
    to the requested percentage.
    """

    def volume_up(self, steps: int) -> None:
        _send_virtual_key(VK_VOLUME_UP, steps=steps)

    def volume_down(self, steps: int) -> None:
        _send_virtual_key(VK_VOLUME_DOWN, steps=steps)

    def toggle_mute(self) -> None:
        _send_virtual_key(VK_VOLUME_MUTE, steps=1)

    def set_volume_percent(self, percent: int) -> None:
        bounded = max(0, min(100, percent))
        _send_virtual_key(VK_VOLUME_DOWN, steps=60)
        if bounded:
            _send_virtual_key(VK_VOLUME_UP, steps=max(1, round(bounded / 2)))


class WindowsBluetoothController:
    def __init__(self, runner: CommandRunner | None = None) -> None:
        self._runner = runner or _run_hidden_command

    def status(self) -> ToolResult:
        completed = self._runner(_bluetooth_status_command())
        if completed.returncode != 0:
            return ToolResult(
                success=False,
                message="Bluetooth durumu okunamadi.",
                error=(completed.stderr or completed.stdout or "Bluetooth status command failed."),
                data={
                    "tool_name": SystemControlTool.name,
                    "action": "bluetooth_status",
                    "available": False,
                    "policy": "windows_bluetooth_pnp_allowlisted_commands",
                },
            )
        output = (completed.stdout or "").strip()
        return ToolResult(
            success=True,
            message="Bluetooth durumu okundu.",
            data={
                "tool_name": SystemControlTool.name,
                "action": "bluetooth_status",
                "available": bool(output),
                "status_output": output,
                "policy": "windows_bluetooth_pnp_allowlisted_commands",
            },
        )

    def set_enabled(self, enabled: bool) -> ToolResult:
        action = "bluetooth_on" if enabled else "bluetooth_off"
        completed = self._runner(_bluetooth_set_command(enabled))
        if completed.returncode != 0:
            return ToolResult(
                success=False,
                message=(
                    "Bluetooth degistirilemedi. Windows bu islem icin yonetici izni "
                    "veya cihaz destegi isteyebilir."
                ),
                error=(completed.stderr or completed.stdout or "Bluetooth set command failed."),
                data={
                    "tool_name": SystemControlTool.name,
                    "action": action,
                    "enabled": enabled,
                    "changed": False,
                    "requires_admin_may_fail": True,
                    "policy": "windows_bluetooth_pnp_allowlisted_commands",
                },
            )
        return ToolResult(
            success=True,
            message="Bluetooth acildi." if enabled else "Bluetooth kapatildi.",
            data={
                "tool_name": SystemControlTool.name,
                "action": action,
                "enabled": enabled,
                "changed": True,
                "status_output": (completed.stdout or "").strip(),
                "policy": "windows_bluetooth_pnp_allowlisted_commands",
            },
        )


class SystemControlTool(BaseTool):
    name: ClassVar[str] = "system.control"
    description: ClassVar[str] = (
        "Control common Windows system settings through typed, allowlisted actions. "
        "Use for volume up/down/mute, opening Bluetooth settings, reading Bluetooth "
        "status, and confirmed Bluetooth on/off attempts."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.MEDIUM
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": [
                    "volume_up",
                    "volume_down",
                    "set_volume",
                    "toggle_mute",
                    "open_bluetooth_settings",
                    "bluetooth_status",
                    "bluetooth_on",
                    "bluetooth_off",
                ],
                "description": "Typed system control action.",
            },
            "steps": {
                "type": "integer",
                "description": "Volume key steps for volume_up or volume_down. Defaults to 2.",
                "minimum": 1,
                "maximum": 20,
            },
            "percent": {
                "type": "integer",
                "description": "Target volume percentage for set_volume.",
                "minimum": 0,
                "maximum": 100,
            },
        },
        "required": ["action"],
        "additionalProperties": False,
    }
    HIGH_RISK_ACTIONS: ClassVar[set[str]] = {"bluetooth_on", "bluetooth_off"}

    def __init__(
        self,
        *,
        volume_controller: VolumeController | None = None,
        bluetooth_controller: BluetoothController | None = None,
        settings_opener: SettingsOpener | None = None,
    ) -> None:
        self._volume = volume_controller or WindowsMediaKeyVolumeController()
        self._bluetooth = bluetooth_controller or WindowsBluetoothController()
        self._settings_opener = settings_opener or _open_settings_uri

    def get_risk_level(self, args: Mapping[str, Any] | None = None) -> RiskLevel:
        action = str((args or {}).get("action", "")).strip().casefold()
        if action in self.HIGH_RISK_ACTIONS:
            return RiskLevel.HIGH
        return RiskLevel.MEDIUM

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        action = str(args.get("action", "")).strip().casefold()
        if action == "volume_up":
            steps = _bounded_int(args.get("steps"), default=2, minimum=1, maximum=20)
            self._volume.volume_up(steps)
            return _system_success(action, f"Ses {steps} adim arttirildi.", steps=steps)
        if action == "volume_down":
            steps = _bounded_int(args.get("steps"), default=2, minimum=1, maximum=20)
            self._volume.volume_down(steps)
            return _system_success(action, f"Ses {steps} adim azaltildi.", steps=steps)
        if action == "set_volume":
            percent = _bounded_int(args.get("percent"), default=50, minimum=0, maximum=100)
            self._volume.set_volume_percent(percent)
            return _system_success(
                action,
                f"Ses yaklasik %{percent} seviyesine ayarlandi.",
                percent=percent,
                approximate=True,
            )
        if action == "toggle_mute":
            self._volume.toggle_mute()
            return _system_success(action, "Ses kapatma/acma degistirildi.")
        if action == "open_bluetooth_settings":
            self._settings_opener("ms-settings:bluetooth")
            return _system_success(
                action,
                "Bluetooth ayarlari aciliyor.",
                opened=True,
                policy="settings_uri_only",
            )
        if action == "bluetooth_status":
            return self._bluetooth.status()
        if action == "bluetooth_on":
            return self._bluetooth.set_enabled(True)
        if action == "bluetooth_off":
            return self._bluetooth.set_enabled(False)

        return ToolResult(
            success=False,
            message="Desteklenmeyen sistem islemi.",
            error=f"Unsupported system action: {action}",
            data={
                "tool_name": self.name,
                "action": action,
                "allowed_actions": self.input_schema["properties"]["action"]["enum"],
            },
        )


def _system_success(action: str, message: str, **data: Any) -> ToolResult:
    return ToolResult(
        success=True,
        message=message,
        data={
            "tool_name": SystemControlTool.name,
            "action": action,
            "policy": data.pop("policy", "typed_windows_system_controls_only"),
            **data,
        },
    )


def _bounded_int(value: object, *, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value) if value is not None and str(value).strip() else default
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(maximum, parsed))


def _send_virtual_key(vk_code: int, *, steps: int) -> None:
    if os.name != "nt":
        raise OSError("Windows media key controls are only available on Windows.")
    import ctypes

    for _ in range(max(1, steps)):
        ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)


def _open_settings_uri(uri: str) -> None:
    if os.name != "nt":
        raise OSError("Windows settings URI launch is only available on Windows.")
    os.startfile(uri)  # type: ignore[attr-defined]


def _run_hidden_command(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        list(command),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
        check=False,
    )


def _bluetooth_status_command() -> tuple[str, ...]:
    script = (
        "$ErrorActionPreference='Stop'; "
        "Get-PnpDevice -Class Bluetooth | "
        "Select-Object FriendlyName,Status,InstanceId | ConvertTo-Json -Compress"
    )
    return _powershell_command(script)


def _bluetooth_set_command(enabled: bool) -> tuple[str, ...]:
    verb = "Enable-PnpDevice" if enabled else "Disable-PnpDevice"
    script = (
        "$ErrorActionPreference='Stop'; "
        "$devices=Get-PnpDevice -Class Bluetooth | "
        "Where-Object { $_.FriendlyName -and $_.FriendlyName -notmatch 'Enumerator' }; "
        f"$devices | {verb} -Confirm:$false; "
        "$devices | Select-Object FriendlyName,Status,InstanceId | ConvertTo-Json -Compress"
    )
    return _powershell_command(script)


def _powershell_command(script: str) -> tuple[str, ...]:
    return (
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        script,
    )
