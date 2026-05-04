from __future__ import annotations

import subprocess
from collections.abc import Callable, Mapping, Sequence
from typing import Any, ClassVar

from jarvis.safety.risk import RiskLevel
from jarvis.tools.base import BaseTool
from jarvis.tools.schemas import ToolResult

LaunchCallable = Callable[[Sequence[str]], None]


class AppLauncherTool(BaseTool):
    name: ClassVar[str] = "app.launch"
    description: ClassVar[str] = "Open a whitelisted desktop application."
    risk_level: ClassVar[RiskLevel] = RiskLevel.MEDIUM
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "app": {
                "type": "string",
                "description": "Whitelisted app name, e.g. chrome, vscode, spotify, steam.",
            }
        },
        "required": ["app"],
        "additionalProperties": False,
    }

    DEFAULT_WHITELIST: ClassVar[dict[str, tuple[str, ...]]] = {
        "chrome": ("chrome",),
        "google chrome": ("chrome",),
        "vscode": ("code",),
        "vs code": ("code",),
        "visual studio code": ("code",),
        "spotify": ("spotify",),
        "steam": ("steam",),
    }

    def __init__(
        self,
        whitelist: Mapping[str, Sequence[str]] | None = None,
        launcher: LaunchCallable | None = None,
    ) -> None:
        source = whitelist or self.DEFAULT_WHITELIST
        self._whitelist = {key.casefold(): tuple(value) for key, value in source.items()}
        self._launcher = launcher or self._default_launcher

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        app = str(args.get("app", "")).strip().casefold()
        if not app:
            return ToolResult(success=False, message="App name is required.", error="Missing app.")

        command = self._whitelist.get(app)
        if command is None:
            return ToolResult(
                success=False,
                message="Application is not whitelisted.",
                error=f"App is not allowed: {app}",
                data={"app": app},
            )

        try:
            self._launcher(command)
        except OSError as exc:
            return ToolResult(
                success=False,
                message="Failed to launch application.",
                error=str(exc),
                data={"app": app, "command": list(command)},
            )

        return ToolResult(
            success=True,
            message="Application launch requested.",
            data={"app": app, "command": list(command)},
        )

    @staticmethod
    def _default_launcher(command: Sequence[str]) -> None:
        subprocess.Popen(  # noqa: S603
            list(command),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
