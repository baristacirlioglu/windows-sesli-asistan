from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable, Iterable, Mapping, Sequence
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, ClassVar

from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult

LaunchCallable = Callable[[Sequence[str]], None]
DiscoveryResult = tuple[str, str]
AppDiscoverer = Callable[[str], DiscoveryResult | None]
SHELL_OPEN_COMMAND = "__atlas_shell_open__"


class AppLauncherTool(BaseTool):
    name: ClassVar[str] = "app.launch"
    description: ClassVar[str] = (
        "Open an installed Windows desktop or Store app by name. Prefer this when "
        "the user says to open WhatsApp, Telegram, Spotify, Discord, Chrome, or any "
        "other app on the computer. Use browser.open_url only when the user asks for "
        "a website or no local app is found."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.MEDIUM
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "app": {
                "type": "string",
                "description": (
                    "Whitelisted app name or alias, e.g. chrome, edge, vscode, "
                    "spotify, steam, discord, whatsapp, telegram, notepad, calculator, "
                    "paint. Turkish aliases and minor spelling mistakes are supported."
                ),
            }
        },
        "required": ["app"],
        "additionalProperties": False,
    }

    DEFAULT_WHITELIST: ClassVar[dict[str, tuple[str, ...]]] = {
        "chrome": ("chrome",),
        "google chrome": ("chrome",),
        "krom": ("chrome",),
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
        "whatsapp": ("WhatsApp",),
        "whats app": ("WhatsApp",),
        "wahtsapp": ("WhatsApp",),
        "telegram": ("Telegram",),
        "vlc": ("vlc",),
        "vlc media player": ("vlc",),
        "notepad": ("notepad",),
        "not defteri": ("notepad",),
        "calculator": ("calc",),
        "calc": ("calc",),
        "hesap makinesi": ("calc",),
        "paint": ("mspaint",),
        "mspaint": ("mspaint",),
        "explorer": ("explorer",),
        "file explorer": ("explorer",),
        "dosya gezgini": ("explorer",),
        # Phase 16: extended Turkish aliases and common natural forms
        "chrome'u ac": ("chrome",),
        "kromu ac": ("chrome",),
        "chrome ac": ("chrome",),
        "edge'i ac": ("msedge",),
        "firefox'u ac": ("firefox",),
        "firefox ac": ("firefox",),
        "spotify'i ac": ("spotify",),
        "spotify ac": ("spotify",),
        "spotify'i baslat": ("spotify",),
        "discord'u ac": ("discord",),
        "discord ac": ("discord",),
        "steam'i ac": ("steam",),
        "steam ac": ("steam",),
        "vs code'u ac": ("code",),
        "vscode'u ac": ("code",),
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
        normalized_app = _normalize_natural_command(requested_app)
        if not normalized_app:
            return ToolResult(
                success=False,
                message="Hangi uygulamayi acmami istiyorsun?",
                error="Missing app.",
            )

        pre_resolved: DiscoveryResult | None = None
        command = self._whitelist.get(normalized_app)
        if command is None:
            # Try stripping common Turkish suffixes for better alias matching
            stripped = _strip_turkish_verb_suffix(normalized_app)
            if stripped != normalized_app:
                command = self._whitelist.get(stripped)

        if command is None:
            discovered = self._discoverer(requested_app)
            if discovered is None:
                return ToolResult(
                    success=False,
                    message=f"'{requested_app}' uygulamasi bulunamadi.",
                    error=f"App was not found: {normalized_app}",
                    data={
                        "tool_name": self.name,
                        "requested_app": requested_app,
                        "normalized_app": normalized_app,
                        "allowed": True,
                        "launched": False,
                        "discovery_source": "not_found",
                    },
                )
            command = (discovered[0],)
            pre_resolved = discovered

        if not command or not str(command[0]).strip():
            return ToolResult(
                success=False,
                message="Uygulama komutu gecersiz.",
                error="Whitelisted command is empty.",
                data={
                    "tool_name": self.name,
                    "requested_app": requested_app,
                    "normalized_app": normalized_app,
                    "allowed": True,
                    "launched": False,
                },
            )

        if pre_resolved is not None:
            resolved_command, discovery_source = _command_from_discovered_target(pre_resolved)
        else:
            resolved_command, discovery_source = self._resolve_command(command)
        try:
            self._launcher(resolved_command)
        except OSError as exc:
            return ToolResult(
                success=False,
                message=f"'{requested_app}' acilirken hata olustu.",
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

        display_name = _display_name(requested_app)
        return ToolResult(
            success=True,
            message=f"{display_name} aciliyor.",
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
        if _is_shell_open_target(executable):
            return ((SHELL_OPEN_COMMAND, executable), "shell_open_target")

        discovered = self._discoverer(executable)
        if discovered is None:
            return tuple(command), "whitelist_fallback"

        executable_path, source = discovered
        if _is_shell_open_target(executable_path):
            return ((SHELL_OPEN_COMMAND, executable_path), source)
        return (executable_path, *tuple(command[1:])), source

    @staticmethod
    def _default_launcher(command: Sequence[str]) -> None:
        if len(command) >= 2 and command[0] == SHELL_OPEN_COMMAND:
            if os.name != "nt":
                raise OSError("Shell app launching is only available on Windows.")
            os.startfile(str(command[1]))  # type: ignore[attr-defined]
            return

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
            for discoverer in (
                cls._discover_from_windows_app_paths,
                cls._discover_from_start_apps,
                cls._discover_from_start_menu_shortcuts,
            ):
                match = discoverer(executable)
                if match is not None:
                    return match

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

    @staticmethod
    def _discover_from_start_apps(app_name: str) -> DiscoveryResult | None:
        if os.name != "nt":
            return None

        command = (
            "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
            "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"
        )
        try:
            completed = subprocess.run(  # noqa: S603
                [
                    "powershell",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    command,
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None

        if completed.returncode != 0 or not completed.stdout.strip():
            return None

        try:
            decoded = json.loads(completed.stdout)
        except json.JSONDecodeError:
            return None

        items = decoded if isinstance(decoded, list) else [decoded]
        candidates: list[tuple[str, str]] = []
        for item in items:
            if not isinstance(item, Mapping):
                continue
            name = item.get("Name")
            app_id = item.get("AppID")
            if (
                isinstance(name, str)
                and isinstance(app_id, str)
                and name.strip()
                and app_id.strip()
            ):
                candidates.append((name.strip(), app_id.strip()))

        match = _best_name_match(app_name, (name for name, _ in candidates))
        if match is None:
            return None

        for name, app_id in candidates:
            if name == match:
                return (f"shell:AppsFolder\\{app_id}", "windows_start_apps")
        return None

    @staticmethod
    def _discover_from_start_menu_shortcuts(app_name: str) -> DiscoveryResult | None:
        if os.name != "nt":
            return None

        roots = [
            Path(os.getenv("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
            Path(os.getenv("PROGRAMDATA", ""))
            / "Microsoft"
            / "Windows"
            / "Start Menu"
            / "Programs",
        ]
        shortcuts: list[Path] = []
        for root in roots:
            if not root.exists():
                continue
            try:
                shortcuts.extend(root.rglob("*.lnk"))
            except OSError:
                continue

        match = _best_name_match(app_name, (shortcut.stem for shortcut in shortcuts))
        if match is None:
            return None

        for shortcut in shortcuts:
            if shortcut.stem == match:
                return (str(shortcut), "start_menu_shortcut")
        return None


def _executable_candidates(executable: str) -> tuple[str, ...]:
    executable = executable.strip()
    if not executable:
        return ()
    if executable.casefold().endswith(".exe"):
        return (executable,)
    return (executable, f"{executable}.exe")


def _is_shell_open_target(value: str) -> bool:
    normalized = value.casefold()
    return normalized.startswith("shell:") or normalized.endswith(".lnk")


def _command_from_discovered_target(discovered: DiscoveryResult) -> tuple[tuple[str, ...], str]:
    target, source = discovered
    if _is_shell_open_target(target):
        return (SHELL_OPEN_COMMAND, target), source
    return (target,), source


def _best_name_match(query: str, names: Iterable[str]) -> str | None:
    normalized_query = _normalize_app_name(query)
    if not normalized_query:
        return None

    best_name: str | None = None
    best_score = 0.0
    for name in names:
        if not isinstance(name, str):
            continue
        normalized_name = _normalize_app_name(name)
        if not normalized_name:
            continue
        if normalized_name == normalized_query:
            score = 1.0
        elif normalized_name.startswith(normalized_query):
            score = 0.92
        elif normalized_query in normalized_name:
            score = 0.84
        else:
            score = SequenceMatcher(None, normalized_query, normalized_name).ratio()

        if score > best_score:
            best_name = name
            best_score = score

    return best_name if best_score >= 0.78 else None


def _normalize_app_name(value: str) -> str:
    normalized = value.strip().casefold()
    normalized = normalized.translate(
        str.maketrans(
            {
                "ç": "c",
                "ı": "i",
                "ğ": "g",
                "ü": "u",
                "ş": "s",
                "ö": "o",
            }
        )
    )
    return re.sub(r"[^a-z0-9]+", "", normalized)


def _normalize_natural_command(value: str) -> str:
    """Normalize a natural Turkish command like 'Chrome'u aç' to a casefold key."""
    return value.strip().casefold()


def _strip_turkish_verb_suffix(value: str) -> str:
    """Strip trailing Turkish verb patterns like 'u ac', 'i baslat', etc."""
    suffixes = (
        "'u ac",
        "'i ac",
        "'ı ac",
        "'u aç",
        "'i aç",
        "'ı aç",
        "u ac",
        "i ac",
        " ac",
        " aç",
        "'u baslat",
        "'i baslat",
        "'ı baslat",
        "u baslat",
        "i baslat",
        " baslat",
    )
    for suffix in suffixes:
        if value.endswith(suffix):
            return value[: -len(suffix)].strip()
    return value


def _display_name(requested_app: str) -> str:
    """Return a clean display name for spoken/UI result."""
    name = requested_app.strip()
    # Remove trailing Turkish verb commands for display
    for pattern in (
        "'u aç",
        "'i aç",
        "'ı aç",
        "'u ac",
        "'i ac",
        "'ı ac",
        " aç",
        " ac",
        " başlat",
        " baslat",
    ):
        if name.casefold().endswith(pattern):
            name = name[: -len(pattern)].strip()
            break
    return name or requested_app
