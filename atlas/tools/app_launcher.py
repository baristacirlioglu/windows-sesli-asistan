from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from typing import Any, ClassVar

from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult

LaunchCallable = Callable[[Sequence[str]], None]
DiscoveryResult = tuple[str, str]
AppDiscoverer = Callable[[str], DiscoveryResult | None]


class AppLauncherTool(BaseTool):
    name: ClassVar[str] = "app.launch"
    description: ClassVar[str] = (
        "Open a whitelisted desktop application after Windows/PATH discovery."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.MEDIUM
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "app": {
                "type": "string",
                "description": (
                    "Whitelisted app name or alias, e.g. chrome, edge, vscode, "
                    "spotify, steam, discord."
                ),
            }
        },
        "required": ["app"],
        "additionalProperties": False,
    }

    DEFAULT_WHITELIST: ClassVar[dict[str, tuple[str, ...]]] = {
        "chrome": ("chrome",),
        "google chrome": ("chrome",),
        "edge": ("msedge",),
        "microsoft edge": ("msedge",),
        "firefox": ("firefox",),
        "mozilla firefox": ("firefox",),
        "brave": ("brave",),
        "brave browser": ("brave",),
        "vscode": ("code",),
        "vs code": ("code",),
        "visual studio code": ("code",),
        "spotify": ("spotify",),
        "steam": ("steam",),
        "discord": ("discord",),
        "vlc": ("vlc",),
        "vlc media player": ("vlc",),
    }

    def __init__(
        self,
        whitelist: Mapping[str, Sequence[str]] | None = None,
        launcher: LaunchCallable | None = None,
        discoverer: AppDiscoverer | None = None,
    ) -> None:
        source = whitelist or self.DEFAULT_WHITELIST
        self._whitelist = {key.casefold(): tuple(value) for key, value in source.items()}
        self._launcher = launcher or self._default_launcher
        self._discoverer = discoverer or self._discover_command

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        requested_app = str(args.get("app", "")).strip()
        normalized_app = requested_app.casefold()
        if not normalized_app:
            return ToolResult(success=False, message="App name is required.", error="Missing app.")

        command = self._whitelist.get(normalized_app)
        if command is None:
            return ToolResult(
                success=False,
                message="Application is not whitelisted.",
                error=f"App is not allowed: {normalized_app}",
                data={
                    "tool_name": self.name,
                    "requested_app": requested_app,
                    "normalized_app": normalized_app,
                    "allowed": False,
                    "launched": False,
                },
            )

        if not command or not str(command[0]).strip():
            return ToolResult(
                success=False,
                message="Whitelisted application command is invalid.",
                error="Whitelisted command is empty.",
                data={
                    "tool_name": self.name,
                    "requested_app": requested_app,
                    "normalized_app": normalized_app,
                    "allowed": True,
                    "launched": False,
                },
            )

        resolved_command, discovery_source = self._resolve_command(command)
        try:
            self._launcher(resolved_command)
        except OSError as exc:
            return ToolResult(
                success=False,
                message="Failed to launch application.",
                error=str(exc),
                data={
                    "tool_name": self.name,
                    "requested_app": requested_app,
                    "normalized_app": normalized_app,
                    "command": list(resolved_command),
                    "discovery_source": discovery_source,
                    "allowed": True,
                    "launched": False,
                },
            )

        return ToolResult(
            success=True,
            message="Application launch requested.",
            data={
                "tool_name": self.name,
                "requested_app": requested_app,
                "normalized_app": normalized_app,
                "command": list(resolved_command),
                "discovery_source": discovery_source,
                "allowed": True,
                "launched": True,
            },
        )

    def _resolve_command(self, command: Sequence[str]) -> tuple[tuple[str, ...], str]:
        executable = str(command[0]).strip()
        discovered = self._discoverer(executable)
        if discovered is None:
            return tuple(command), "whitelist_fallback"

        executable_path, source = discovered
        return (executable_path, *tuple(command[1:])), source

    @staticmethod
    def _default_launcher(command: Sequence[str]) -> None:
        subprocess.Popen(  # noqa: S603
            list(command),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    @classmethod
    def _discover_command(cls, executable: str) -> DiscoveryResult | None:
        path_match = cls._discover_from_path(executable)
        if path_match is not None:
            return path_match

        if os.name == "nt":
            return cls._discover_from_windows_app_paths(executable)

        return None

    @staticmethod
    def _discover_from_path(executable: str) -> DiscoveryResult | None:
        for candidate in _executable_candidates(executable):
            found = shutil.which(candidate)
            if found:
                return (found, "path")
        return None

    @staticmethod
    def _discover_from_windows_app_paths(executable: str) -> DiscoveryResult | None:
        try:
            import winreg
        except ImportError:
            return None

        registry_roots = (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE)
        subkey_prefixes = (
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths",
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths",
        )
        for candidate in _executable_candidates(executable):
            key_name = candidate if candidate.casefold().endswith(".exe") else f"{candidate}.exe"
            for root in registry_roots:
                for prefix in subkey_prefixes:
                    try:
                        with winreg.OpenKey(root, rf"{prefix}\{key_name}") as key:
                            value, _ = winreg.QueryValueEx(key, "")
                    except OSError:
                        continue
                    if isinstance(value, str) and value.strip():
                        return (value.strip(), "windows_app_paths")
        return None


def _executable_candidates(executable: str) -> tuple[str, ...]:
    executable = executable.strip()
    if not executable:
        return ()
    if executable.casefold().endswith(".exe"):
        return (executable,)
    return (executable, f"{executable}.exe")
