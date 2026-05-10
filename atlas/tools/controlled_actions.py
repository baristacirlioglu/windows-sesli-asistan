from __future__ import annotations

import webbrowser
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import urlencode

from atlas.safety.risk import RiskLevel
from atlas.tools.app_launcher import AppDiscoverer, AppLauncherTool
from atlas.tools.base import BaseTool
from atlas.tools.browser import BrowserTool
from atlas.tools.schemas import ToolResult

UrlOpener = Callable[[str], bool]
BrowserLauncher = Callable[[str, str], bool]
CommandLauncher = Callable[[Sequence[str]], None]

BROWSER_EXECUTABLES: dict[str, str] = {
    "chrome": "chrome",
    "edge": "msedge",
    "firefox": "firefox",
    "brave": "brave",
}

CONTROLLED_APP_ALIASES: dict[str, str] = {
    "brave": "brave",
    "brave browser": "brave",
    "calculator": "calculator",
    "calc": "calculator",
    "chrome": "chrome",
    "discord": "discord",
    "dosya gezgini": "explorer",
    "edge": "edge",
    "explorer": "explorer",
    "file explorer": "explorer",
    "firefox": "firefox",
    "google chrome": "chrome",
    "hesap makinesi": "calculator",
    "krom": "chrome",
    "microsoft edge": "edge",
    "not defteri": "notepad",
    "notepad": "notepad",
    "paint": "paint",
    "spotify": "spotify",
    "steam": "steam",
    "telegram": "telegram",
    "vlc": "vlc",
    "vlc media player": "vlc",
    "vs code": "vscode",
    "vscode": "vscode",
    "visual studio code": "vscode",
    "whatsapp": "whatsapp",
}


class ControlledBrowserActionTool(BaseTool):
    name: ClassVar[str] = "browser.controlled_action"
    description: ClassVar[str] = (
        "Perform typed, safe browser actions without raw screen automation. Use this "
        "for requests like opening a validated URL, searching the web, or searching "
        "YouTube in the default browser or a whitelisted browser such as Chrome."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.LOW
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["open_url", "search_web", "search_youtube"],
                "description": (
                    "open_url validates and opens an http/https URL; search_web opens "
                    "a safe web search; search_youtube opens YouTube search results."
                ),
            },
            "target_browser": {
                "type": "string",
                "enum": ["default", "chrome", "edge", "firefox", "brave"],
                "description": (
                    "Browser target. Use default unless the user explicitly asks for "
                    "Chrome, Edge, Firefox or Brave."
                ),
                "default": "default",
            },
            "url": {
                "type": "string",
                "description": "Absolute http or https URL for open_url.",
            },
            "query": {
                "type": "string",
                "description": "Search query for search_web or search_youtube.",
            },
        },
        "required": ["action"],
        "additionalProperties": False,
    }

    def __init__(
        self,
        *,
        opener: UrlOpener | None = None,
        browser_launcher: BrowserLauncher | None = None,
    ) -> None:
        self._opener = opener or webbrowser.open_new_tab
        self._browser_launcher = browser_launcher or _default_browser_launcher

    def get_risk_level(self, args: Mapping[str, Any] | None = None) -> RiskLevel:
        target_browser = _normalize_target_browser((args or {}).get("target_browser"))
        return RiskLevel.MEDIUM if target_browser != "default" else RiskLevel.LOW

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        action = str(args.get("action", "")).strip().casefold()
        target_browser = _normalize_target_browser(args.get("target_browser"))

        if target_browser not in {"default", *BROWSER_EXECUTABLES.keys()}:
            return ToolResult(
                success=False,
                message="Desteklenmeyen tarayici hedefi.",
                error=f"Unsupported browser target: {target_browser}",
                data={
                    "tool_name": self.name,
                    "action": action,
                    "target_browser": target_browser,
                    "opened": False,
                    "allowed_targets": ["default", *BROWSER_EXECUTABLES.keys()],
                },
            )

        if action == "open_url":
            return self._open_url_action(args, target_browser)
        if action == "search_web":
            return self._search_action(args, target_browser, provider="web")
        if action == "search_youtube":
            return self._search_action(args, target_browser, provider="youtube")

        return ToolResult(
            success=False,
            message="Desteklenmeyen tarayici islemi.",
            error=f"Unsupported action: {action}",
            data={
                "tool_name": self.name,
                "action": action,
                "target_browser": target_browser,
                "opened": False,
                "allowed_actions": ["open_url", "search_web", "search_youtube"],
            },
        )

    def _open_url_action(
        self,
        args: Mapping[str, Any],
        target_browser: str,
    ) -> ToolResult:
        requested_url = str(args.get("url", "")).strip()
        validated_url, validation_error = BrowserTool._validate_url(requested_url)
        if validation_error or validated_url is None:
            return ToolResult(
                success=False,
                message="Gecersiz veya guvensiz URL.",
                error=validation_error,
                data={
                    "tool_name": self.name,
                    "action": "open_url",
                    "requested_url": requested_url,
                    "target_browser": target_browser,
                    "opened": False,
                    "policy": "typed_http_https_browser_actions_only",
                },
            )

        return self._open_validated_url(
            url=validated_url.url,
            action="open_url",
            target_browser=target_browser,
            success_message=f"{validated_url.host} tarayicida aciliyor.",
            data={
                "requested_url": requested_url,
                "scheme": validated_url.scheme,
                "host": validated_url.host,
            },
        )

    def _search_action(
        self,
        args: Mapping[str, Any],
        target_browser: str,
        *,
        provider: str,
    ) -> ToolResult:
        query = str(args.get("query", "")).strip()
        if not query:
            return ToolResult(
                success=False,
                message="Arama sorgusu gerekiyor.",
                error="Missing query.",
                data={
                    "tool_name": self.name,
                    "action": f"search_{provider}",
                    "target_browser": target_browser,
                    "opened": False,
                },
            )
        if len(query) > 200:
            return ToolResult(
                success=False,
                message="Arama sorgusu cok uzun.",
                error="Search query is limited to 200 characters.",
                data={
                    "tool_name": self.name,
                    "action": f"search_{provider}",
                    "target_browser": target_browser,
                    "query_length": len(query),
                    "opened": False,
                },
            )

        if provider == "youtube":
            url = "https://www.youtube.com/results?" + urlencode({"search_query": query})
            message = f"YouTube'da '{query}' aratiliyor."
        else:
            url = "https://www.google.com/search?" + urlencode({"q": query})
            message = f"Web'de '{query}' aratiliyor."

        return self._open_validated_url(
            url=url,
            action=f"search_{provider}",
            target_browser=target_browser,
            success_message=message,
            data={"query": query, "provider": provider},
        )

    def _open_validated_url(
        self,
        *,
        url: str,
        action: str,
        target_browser: str,
        success_message: str,
        data: dict[str, Any],
    ) -> ToolResult:
        validated_url, validation_error = BrowserTool._validate_url(url)
        if validation_error or validated_url is None:
            return ToolResult(
                success=False,
                message="Olusturulan URL guvenli degil.",
                error=validation_error,
                data={
                    "tool_name": self.name,
                    "action": action,
                    "url": url,
                    "target_browser": target_browser,
                    "opened": False,
                    "policy": "typed_http_https_browser_actions_only",
                },
            )

        try:
            if target_browser == "default":
                opened = self._opener(validated_url.url)
                opener = "default_browser"
            else:
                opened = self._browser_launcher(target_browser, validated_url.url)
                opener = "whitelisted_browser_app"
        except Exception as exc:
            return ToolResult(
                success=False,
                message="Tarayici islemi baslatilamadi.",
                error=str(exc),
                data={
                    "tool_name": self.name,
                    "action": action,
                    "url": validated_url.url,
                    "target_browser": target_browser,
                    "opened": False,
                    **data,
                },
            )

        if not opened:
            return ToolResult(
                success=False,
                message="Tarayici islemi kabul etmedi.",
                error="Browser opener returned False.",
                data={
                    "tool_name": self.name,
                    "action": action,
                    "url": validated_url.url,
                    "target_browser": target_browser,
                    "opened": False,
                    **data,
                },
            )

        return ToolResult(
            success=True,
            message=success_message,
            data={
                "tool_name": self.name,
                "action": action,
                "url": validated_url.url,
                "target_browser": target_browser,
                "opened": True,
                "opener": opener,
                "policy": "typed_http_https_browser_actions_only",
                **data,
            },
        )


class ControlledAppActionTool(BaseTool):
    name: ClassVar[str] = "app.controlled_action"
    description: ClassVar[str] = (
        "Perform typed, whitelisted desktop app actions without raw click/type "
        "automation. Use open_app for safe app launches and open_vscode_project "
        "when the user asks to open this project in VS Code."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.MEDIUM
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["open_app", "open_vscode_project"],
                "description": (
                    "open_app launches a whitelisted app; open_vscode_project opens "
                    "an existing workspace or home directory in VS Code."
                ),
            },
            "app": {
                "type": "string",
                "description": "Whitelisted app alias for open_app.",
            },
            "project_path": {
                "type": "string",
                "description": (
                    "Optional directory for open_vscode_project. Relative paths are "
                    "resolved from the Atlas workspace."
                ),
            },
        },
        "required": ["action"],
        "additionalProperties": False,
    }

    def __init__(
        self,
        *,
        workspace_root: Path | str | None = None,
        home_root: Path | str | None = None,
        launcher: CommandLauncher | None = None,
        discoverer: AppDiscoverer | None = None,
        app_launcher: AppLauncherTool | None = None,
    ) -> None:
        self._workspace_root = Path(workspace_root or Path.cwd()).resolve()
        self._home_root = Path(home_root or Path.home()).resolve()
        self._launcher = launcher or AppLauncherTool._default_launcher
        self._discoverer = discoverer or AppLauncherTool._discover_command
        self._app_launcher = app_launcher or AppLauncherTool(
            launcher=self._launcher,
            discoverer=self._discoverer,
        )

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        action = str(args.get("action", "")).strip().casefold()
        if action == "open_app":
            return self._open_app(args)
        if action == "open_vscode_project":
            return self._open_vscode_project(args)

        return ToolResult(
            success=False,
            message="Desteklenmeyen uygulama islemi.",
            error=f"Unsupported action: {action}",
            data={
                "tool_name": self.name,
                "action": action,
                "launched": False,
                "allowed_actions": ["open_app", "open_vscode_project"],
            },
        )

    def _open_app(self, args: Mapping[str, Any]) -> ToolResult:
        requested_app = str(args.get("app", "")).strip()
        canonical_app = _resolve_controlled_app_alias(requested_app)
        if canonical_app is None:
            return ToolResult(
                success=False,
                message="Bu uygulama kontrollu acma listesinde degil.",
                error="App is not in the controlled action whitelist.",
                data={
                    "tool_name": self.name,
                    "action": "open_app",
                    "requested_app": requested_app,
                    "launched": False,
                    "policy": "controlled_whitelisted_app_actions_only",
                },
            )

        result = self._app_launcher.run({"app": canonical_app})
        data = {
            **result.data,
            "tool_name": self.name,
            "delegated_tool_name": AppLauncherTool.name,
            "action": "open_app",
            "requested_app": requested_app,
            "canonical_app": canonical_app,
            "controlled": True,
            "policy": "controlled_whitelisted_app_actions_only",
        }
        return ToolResult(
            success=result.success,
            message=result.message,
            data=data,
            error=result.error,
            pending_confirmation_id=result.pending_confirmation_id,
        )

    def _open_vscode_project(self, args: Mapping[str, Any]) -> ToolResult:
        project_path, error = self._resolve_project_path(args.get("project_path"))
        if error or project_path is None:
            return ToolResult(
                success=False,
                message="VS Code icin guvenli bir proje klasoru gerekiyor.",
                error=error,
                data={
                    "tool_name": self.name,
                    "action": "open_vscode_project",
                    "launched": False,
                    "policy": "existing_directory_under_workspace_or_home",
                },
            )

        command, discovery_source = _resolve_executable_command(
            "code",
            (str(project_path),),
            self._discoverer,
        )
        try:
            self._launcher(command)
        except OSError as exc:
            return ToolResult(
                success=False,
                message="VS Code proje klasoru acilamadi.",
                error=str(exc),
                data={
                    "tool_name": self.name,
                    "action": "open_vscode_project",
                    "app": "vscode",
                    "project_path": str(project_path),
                    "command": list(command),
                    "discovery_source": discovery_source,
                    "launched": False,
                    "policy": "existing_directory_under_workspace_or_home",
                },
            )

        return ToolResult(
            success=True,
            message="VS Code proje klasorunu aciyor.",
            data={
                "tool_name": self.name,
                "action": "open_vscode_project",
                "app": "vscode",
                "project_path": str(project_path),
                "workspace_root": str(self._workspace_root),
                "command": list(command),
                "discovery_source": discovery_source,
                "launched": True,
                "policy": "existing_directory_under_workspace_or_home",
            },
        )

    def _resolve_project_path(self, value: object) -> tuple[Path | None, str | None]:
        raw_path = str(value or "").strip()
        candidate = Path(raw_path) if raw_path else self._workspace_root
        if not candidate.is_absolute():
            candidate = self._workspace_root / candidate

        try:
            resolved = candidate.resolve()
        except OSError as exc:
            return None, str(exc)

        if not resolved.exists():
            return None, "Project path must exist."
        if not resolved.is_dir():
            return None, "Project path must be a directory."
        if not (
            _is_relative_to(resolved, self._workspace_root)
            or _is_relative_to(resolved, self._home_root)
        ):
            return None, "Project path must stay inside the Atlas workspace or user home."
        return resolved, None


def _default_browser_launcher(target_browser: str, url: str) -> bool:
    executable = BROWSER_EXECUTABLES[target_browser]
    command, _ = _resolve_executable_command(
        executable,
        (url,),
        AppLauncherTool._discover_command,
    )
    AppLauncherTool._default_launcher(command)
    return True


def _resolve_executable_command(
    executable: str,
    arguments: Sequence[str],
    discoverer: AppDiscoverer,
) -> tuple[tuple[str, ...], str]:
    discovered = discoverer(executable)
    if discovered is None:
        return (executable, *tuple(arguments)), "whitelist_fallback"

    target, source = discovered
    if _is_shell_open_target(target):
        return (executable, *tuple(arguments)), f"{source}_shell_target_skipped"
    return (target, *tuple(arguments)), source


def _resolve_controlled_app_alias(value: str) -> str | None:
    normalized = _normalize_natural_app_request(value)
    if not normalized:
        return None
    return CONTROLLED_APP_ALIASES.get(normalized)


def _normalize_target_browser(value: object) -> str:
    target = str(value or "default").strip().casefold()
    return target or "default"


def _normalize_natural_app_request(value: str) -> str:
    normalized = value.strip().casefold()
    for suffix in (" ac", " aç", " baslat", " başlat"):
        if normalized.endswith(suffix):
            normalized = normalized[: -len(suffix)].strip()
            break
    for suffix in ("'u", "'i", "'ı", "'ü", "u", "i"):
        if normalized.endswith(suffix):
            without_suffix = normalized[: -len(suffix)].strip()
            if without_suffix in CONTROLLED_APP_ALIASES:
                normalized = without_suffix
            break
    return normalized


def _is_shell_open_target(value: str) -> bool:
    normalized = value.casefold()
    return normalized.startswith("shell:") or normalized.endswith(".lnk")


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True
