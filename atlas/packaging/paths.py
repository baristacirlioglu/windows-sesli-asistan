"""Release-mode path resolution for Atlas packaging.

``bundle_root()`` identifies where the application code is running from:
the PyInstaller --onedir folder in frozen mode, or ``Path.cwd()`` in source
mode.  User-mutable files use ``user_data_root()`` instead.  In frozen mode
that is the current user's AppData/Local Atlas folder so release runs never
write settings, memory, logs or diagnostics into the bundle directory.  In
source/dev mode the historical ``Path.cwd()`` behavior is preserved.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# PyInstaller sets ``sys.frozen`` when running inside a frozen bundle.
_FROZEN: bool = getattr(sys, "frozen", False)
APP_NAME = "Atlas"
USER_DATA_ENV_VAR = "ATLAS_USER_DATA_DIR"


def is_frozen() -> bool:
    """Return True when running inside a PyInstaller bundle."""
    return _FROZEN


def bundle_root() -> Path:
    """Return the directory that contains the frozen executable, or cwd.

    In a PyInstaller --onedir build this is the directory that holds
    ``atlas-assistant.exe`` and the ``_internal/`` support folder.  This is
    an application/runtime path, not the default location for user data.
    """
    if _FROZEN:
        return Path(sys.executable).resolve().parent
    return Path.cwd().resolve()


def user_data_root() -> Path:
    """Return the base directory for user-mutable Atlas files.

    ``ATLAS_USER_DATA_DIR`` is an explicit override for tests, portable
    experiments and advanced users.  Without it, frozen releases use
    ``%LOCALAPPDATA%\\Atlas`` while source/dev runs keep using ``Path.cwd()``.
    """
    override = os.getenv(USER_DATA_ENV_VAR)
    if override:
        return Path(override).expanduser().resolve()

    if not _FROZEN:
        return Path.cwd().resolve()

    local_app_data = os.getenv("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data).expanduser().resolve() / APP_NAME
    return Path.home().expanduser().resolve() / "AppData" / "Local" / APP_NAME


def resolve_user_data_path(relative: str | Path, *, base_dir: str | Path | None = None) -> Path:
    """Resolve a user-data path relative to AppData/user-data or dev cwd.

    This is used for:
    - ``.env``
    - ``atlas_settings.json``
    - ``atlas_memory.sqlite3``
    - ``diagnostics/``
    - ``atlas.log``
    - ``atlas_audit.jsonl``

    Absolute paths are honored.  ``base_dir`` lets callers anchor relative
    paths to a known env/user-data directory after config loading.
    """
    p = Path(relative)
    if p.is_absolute():
        return p
    if base_dir is not None:
        return Path(base_dir).expanduser().resolve() / p
    return user_data_root() / p


def env_file_path() -> Path:
    """Return the ``.env`` file path for the current runtime mode."""
    override = os.getenv("ATLAS_ENV_FILE")
    if override:
        return Path(override).expanduser().resolve()
    return resolve_user_data_path(".env")
