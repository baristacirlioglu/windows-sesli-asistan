"""Windows Startup folder shortcut management for Atlas.

Atlas uses a per-user Startup folder shortcut instead of Task Scheduler.  That
keeps install/uninstall visible to the user, avoids elevation, and works for a
standard Windows account.  The helper functions here only manage the single
``Atlas Assistant.lnk`` file inside the current user's Startup folder.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from atlas.packaging.paths import is_frozen

logger = logging.getLogger(__name__)

SHORTCUT_NAME = "Atlas Assistant.lnk"
SHORTCUT_DESCRIPTION = "Atlas - Windows voice assistant"


@dataclass(frozen=True)
class StartupShortcutSpec:
    shortcut_path: Path
    target_path: str
    arguments: str
    working_directory: str
    description: str = SHORTCUT_DESCRIPTION


def startup_folder() -> Path:
    """Return the current user's Windows Startup folder."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    return (
        Path.home()
        / "AppData"
        / "Roaming"
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "Startup"
    )


def shortcut_path() -> Path:
    """Return the full path for the Atlas startup shortcut."""
    return startup_folder() / SHORTCUT_NAME


def _executable_target() -> tuple[str, str]:
    """Return (target_path, arguments) for the shortcut.

    Frozen mode: (path-to-atlas-assistant.exe, "")
    Dev mode: (sys.executable, "-m atlas.app.main")
    """
    if is_frozen():
        return (sys.executable, "")
    return (sys.executable, "-m atlas.app.main")


def startup_shortcut_spec() -> StartupShortcutSpec:
    """Return shortcut target, args and working directory without mutating disk."""
    target, arguments = _executable_target()
    working_directory = str(Path(target).resolve().parent) if is_frozen() else str(Path.cwd())
    return StartupShortcutSpec(
        shortcut_path=shortcut_path(),
        target_path=target,
        arguments=arguments,
        working_directory=working_directory,
    )


def install_startup_shortcut(
    *,
    overwrite: bool = True,
    creator: Callable[[StartupShortcutSpec], Path] | None = None,
) -> Path:
    """Create the Atlas Startup shortcut.

    Existing ``Atlas Assistant.lnk`` is overwritten in place by default.  Set
    ``overwrite=False`` to leave an existing shortcut untouched.  Returns the
    shortcut path and raises RuntimeError on failure.
    """
    spec = startup_shortcut_spec()
    dest = _ensure_safe_shortcut_path(spec.shortcut_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not overwrite:
        logger.info("startup_shortcut_exists_left_unchanged", extra={"path": str(dest)})
        return dest

    if creator is not None:
        return creator(spec)

    try:
        return _create_shortcut_com(spec)
    except Exception:
        logger.debug("shortcut_com_failed_trying_powershell", exc_info=True)

    return _create_shortcut_powershell(spec)


def remove_startup_shortcut() -> bool:
    """Remove the Atlas startup shortcut if it exists."""
    dest = _ensure_safe_shortcut_path(shortcut_path())
    if dest.exists():
        dest.unlink()
        logger.info("startup_shortcut_removed", extra={"path": str(dest)})
        return True
    return False


def is_startup_enabled() -> bool:
    """Return True when the startup shortcut exists."""
    return shortcut_path().exists()


def _create_shortcut_com(spec: StartupShortcutSpec) -> Path:
    """Create a shortcut via WScript.Shell COM object."""
    import win32com.client  # type: ignore[import-untyped]

    shell = win32com.client.Dispatch("WScript.Shell")
    shortcut = shell.CreateShortCut(str(spec.shortcut_path))
    shortcut.TargetPath = spec.target_path
    if spec.arguments:
        shortcut.Arguments = spec.arguments
    shortcut.WorkingDirectory = spec.working_directory
    shortcut.Description = spec.description
    shortcut.save()
    logger.info("startup_shortcut_created_com", extra={"path": str(spec.shortcut_path)})
    return spec.shortcut_path


def _create_shortcut_powershell(spec: StartupShortcutSpec) -> Path:
    """Fallback: create shortcut via a PowerShell one-liner."""
    args_line = ""
    if spec.arguments:
        args_line = f"$s.Arguments = {_ps_string(spec.arguments)};"
    ps_script = (
        "$ws = New-Object -ComObject WScript.Shell;"
        f"$s = $ws.CreateShortcut({_ps_string(str(spec.shortcut_path))});"
        f"$s.TargetPath = {_ps_string(spec.target_path)};"
        f"{args_line}"
        f"$s.WorkingDirectory = {_ps_string(spec.working_directory)};"
        f"$s.Description = {_ps_string(spec.description)};"
        "$s.Save();"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"PowerShell shortcut creation failed (exit {result.returncode}): {result.stderr}"
        )
    logger.info("startup_shortcut_created_powershell", extra={"path": str(spec.shortcut_path)})
    return spec.shortcut_path


def _ensure_safe_shortcut_path(path: Path) -> Path:
    resolved = path.resolve()
    startup = startup_folder().resolve()
    if resolved.parent != startup or resolved.suffix.casefold() != ".lnk":
        raise RuntimeError(f"Refusing to manage non-Atlas startup shortcut path: {resolved}")
    return resolved


def _ps_string(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"
