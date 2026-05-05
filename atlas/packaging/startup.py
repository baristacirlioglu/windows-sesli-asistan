"""Windows Startup folder shortcut management for Atlas.

Strategy decision: **Startup folder shortcut** was chosen over Task Scheduler
for the following reasons:

Pros:
  - Zero elevation required — works for standard user accounts.
  - User-visible in shell:startup; easy to discover and remove.
  - Aligns with how lightweight tray apps register on Windows.
  - No dependency on ``schtasks.exe`` or COM automation.

Cons:
  - Runs only at interactive logon (not before login).
  - No retry/restart on crash — but Atlas lifecycle already logs errors
    cleanly and a frozen crash is rare once stabilised.

This module provides helpers to *create* and *remove* a ``.lnk`` shortcut in
the current user's Startup folder.  The shortcut points to the frozen
``atlas-assistant.exe`` (when packaged) or to the Python entrypoint (dev mode).

The actual shortcut creation uses the Windows Script Host COM object
(``WScript.Shell``) via ``win32com`` *or* falls back to a tiny PowerShell
one-liner so that ``pywin32`` is not a required dependency.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

from atlas.packaging.paths import is_frozen

logger = logging.getLogger(__name__)

SHORTCUT_NAME = "Atlas Assistant.lnk"


def startup_folder() -> Path:
    """Return the current user's Windows Startup folder."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    # Fallback — should never happen on a real Windows box.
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

    Frozen mode  → (path-to-atlas-assistant.exe, "")
    Dev mode     → (sys.executable, "-m atlas.app.main")
    """
    if is_frozen():
        return (sys.executable, "")
    return (sys.executable, "-m atlas.app.main")


def install_startup_shortcut() -> Path:
    """Create a .lnk in the Startup folder pointing to Atlas.

    Returns the Path of the created shortcut.  Raises RuntimeError on failure.
    """
    target, arguments = _executable_target()
    dest = shortcut_path()
    dest.parent.mkdir(parents=True, exist_ok=True)

    # Try COM first (no extra dependency needed on many Python installs).
    try:
        return _create_shortcut_com(str(dest), target, arguments)
    except Exception:
        logger.debug("shortcut_com_failed_trying_powershell", exc_info=True)

    return _create_shortcut_powershell(str(dest), target, arguments)


def remove_startup_shortcut() -> bool:
    """Remove the Atlas startup shortcut if it exists.  Returns True if removed."""
    dest = shortcut_path()
    if dest.exists():
        dest.unlink()
        logger.info("startup_shortcut_removed", extra={"path": str(dest)})
        return True
    return False


def is_startup_enabled() -> bool:
    """Return True when the startup shortcut exists."""
    return shortcut_path().exists()


# ── internal helpers ────────────────────────────────────────────────────


def _create_shortcut_com(dest: str, target: str, arguments: str) -> Path:
    """Create a shortcut via WScript.Shell COM object."""
    # pylint: disable=import-outside-toplevel
    import win32com.client  # type: ignore[import-untyped]

    shell = win32com.client.Dispatch("WScript.Shell")
    shortcut = shell.CreateShortCut(dest)
    shortcut.TargetPath = target
    if arguments:
        shortcut.Arguments = arguments
    shortcut.WorkingDirectory = str(Path(target).parent)
    shortcut.Description = "Atlas – Windows voice assistant"
    shortcut.save()
    logger.info("startup_shortcut_created_com", extra={"path": dest})
    return Path(dest)


def _create_shortcut_powershell(dest: str, target: str, arguments: str) -> Path:
    """Fallback: create shortcut via a PowerShell one-liner."""
    # The PowerShell script uses the WScript.Shell COM object from PS.
    args_line = ""
    if arguments:
        args_line = f"$s.Arguments = '{arguments}';"
    ps_script = (
        f"$ws = New-Object -ComObject WScript.Shell;"
        f"$s = $ws.CreateShortcut('{dest}');"
        f"$s.TargetPath = '{target}';"
        f"{args_line}"
        f"$s.WorkingDirectory = '{str(Path(target).parent)}';"
        f"$s.Description = 'Atlas - Windows voice assistant';"
        f"$s.Save();"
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
    logger.info("startup_shortcut_created_powershell", extra={"path": dest})
    return Path(dest)
