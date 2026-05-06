from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, ClassVar

from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult

FolderOpener = Callable[[Path], bool | None]


class FileSystemTool(BaseTool):
    name: ClassVar[str] = "filesystem.open_folder"
    description: ClassVar[str] = (
        "Open an existing folder inside the user's home directory. Destructive file "
        "actions are not implemented."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.MEDIUM
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": (
                    "Folder path, relative to the user's home or absolute under the "
                    "user's home. Aliases: home, desktop/masaustu, documents/belgeler, "
                    "downloads/indirilenler, pictures/resimler, videos/videolar, "
                    "music/muzik."
                ),
            }
        },
        "required": ["path"],
        "additionalProperties": False,
    }
    FOLDER_ALIASES: ClassVar[dict[str, tuple[str, ...]]] = {
        "home": (".",),
        "~": (".",),
        "ev": (".",),
        "ana klasor": (".",),
        "desktop": ("Desktop", "OneDrive/Desktop", "Masaüstü", "OneDrive/Masaüstü"),
        "masaüstü": ("Masaüstü", "OneDrive/Masaüstü", "Desktop", "OneDrive/Desktop"),
        "masaustu": ("Masaüstü", "OneDrive/Masaüstü", "Desktop", "OneDrive/Desktop"),
        "masa ustu": ("Masaüstü", "OneDrive/Masaüstü", "Desktop", "OneDrive/Desktop"),
        "documents": ("Documents", "OneDrive/Documents", "Belgeler", "OneDrive/Belgeler"),
        "belgeler": ("Belgeler", "OneDrive/Belgeler", "Documents", "OneDrive/Documents"),
        "belgelerim": ("Belgeler", "OneDrive/Belgeler", "Documents", "OneDrive/Documents"),
        "downloads": ("Downloads", "İndirilenler"),
        "indirilenler": ("İndirilenler", "Downloads"),
        "indirmeler": ("İndirilenler", "Downloads"),
        "pictures": ("Pictures", "Resimler"),
        "resimler": ("Resimler", "Pictures"),
        "videos": ("Videos", "Videolar"),
        "videolar": ("Videolar", "Videos"),
        "music": ("Music", "Müzik"),
        "muzik": ("Müzik", "Music"),
    }

    def __init__(
        self,
        home_root: Path | str | None = None,
        opener: FolderOpener | None = None,
    ) -> None:
        self._home_root = Path(home_root or Path.home()).expanduser().resolve()
        self._opener = opener or self._default_opener

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        requested_path = str(args.get("path", "")).strip()
        if not requested_path:
            return ToolResult(
                success=False,
                message="Hangi klasoru acmami istiyorsun?",
                error="Missing path.",
                data={
                    "tool_name": self.name,
                    "requested_path": requested_path,
                    "opened": False,
                    "policy": "user_home_existing_directories_only",
                },
            )

        resolved_path, validation_error = self._validate_folder_path(requested_path)
        if validation_error or resolved_path is None:
            reason = _friendly_error(requested_path, validation_error)
            return ToolResult(
                success=False,
                message=reason,
                error=validation_error,
                data={
                    "tool_name": self.name,
                    "requested_path": requested_path,
                    "resolved_path": str(resolved_path) if resolved_path else None,
                    "home_root": str(self._home_root),
                    "opened": False,
                    "policy": "user_home_existing_directories_only",
                },
            )

        try:
            opened = self._opener(resolved_path)
        except OSError as exc:
            return ToolResult(
                success=False,
                message=f"'{requested_path}' klasoru acilirken hata olustu.",
                error=str(exc),
                data={
                    "tool_name": self.name,
                    "requested_path": requested_path,
                    "resolved_path": str(resolved_path),
                    "home_root": str(self._home_root),
                    "opened": False,
                    "policy": "user_home_existing_directories_only",
                },
            )

        if opened is False:
            return ToolResult(
                success=False,
                message="Klasor acici komutu basarisiz oldu.",
                error="Folder opener returned False.",
                data={
                    "tool_name": self.name,
                    "requested_path": requested_path,
                    "resolved_path": str(resolved_path),
                    "home_root": str(self._home_root),
                    "opened": False,
                    "policy": "user_home_existing_directories_only",
                },
            )

        folder_name = resolved_path.name or requested_path
        return ToolResult(
            success=True,
            message=f"{folder_name} klasoru aciliyor.",
            data={
                "tool_name": self.name,
                "requested_path": requested_path,
                "resolved_path": str(resolved_path),
                "home_root": str(self._home_root),
                "opened": True,
                "policy": "user_home_existing_directories_only",
                "destructive_actions_enabled": False,
            },
        )

    def _validate_folder_path(self, raw_path: str) -> tuple[Path | None, str | None]:
        candidate = self._candidate_path(raw_path)

        try:
            resolved = candidate.resolve(strict=True)
        except OSError as exc:
            return candidate, str(exc)

        if not _is_relative_to(resolved, self._home_root):
            return resolved, "Folder path must stay inside the user's home directory."

        if not resolved.is_dir():
            return resolved, "Path must be an existing folder."

        return resolved, None

    def _candidate_path(self, raw_path: str) -> Path:
        alias = self.FOLDER_ALIASES.get(raw_path.casefold())
        if alias is not None:
            return self._first_existing_alias(alias)

        if raw_path.startswith(("~/", "~\\")):
            return self._home_root / raw_path[2:]

        expanded = os.path.expandvars(raw_path)
        candidate = Path(expanded)
        if not candidate.is_absolute():
            candidate = self._home_root / candidate
        return candidate

    def _first_existing_alias(self, aliases: tuple[str, ...]) -> Path:
        candidates = [self._home_root / alias for alias in aliases]
        for candidate in candidates:
            if candidate.exists():
                return candidate
        return candidates[0]

    @staticmethod
    def _default_opener(path: Path) -> bool:
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
            return True

        command = ("open", str(path)) if sys.platform == "darwin" else ("xdg-open", str(path))
        subprocess.Popen(  # noqa: S603
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _friendly_error(requested_path: str, error: str | None) -> str:
    """Return a short, natural error message for spoken UX."""
    if error and "home directory" in error:
        return "Sadece ev klasorunun icindeki klasorleri acabilirim."
    if error and "existing folder" in error:
        return f"'{requested_path}' bir klasor degil veya mevcut degil."
    if error:
        return f"'{requested_path}' klasoru acilamadi."
    return "Klasor yolu gecersiz."
