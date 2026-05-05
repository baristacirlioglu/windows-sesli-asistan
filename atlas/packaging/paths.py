"""Release-mode path resolution for Atlas packaging.

When Atlas runs from a PyInstaller --onedir bundle the working directory is
the bundle root (the folder that contains the ``atlas-assistant.exe``).
User-mutable files (.env, atlas_settings.json, atlas_memory.sqlite3,
diagnostics/) are resolved relative to this bundle root so that the release
layout is self-contained.

When Atlas runs from source (``python -m atlas.app.main``) the existing
``Path.cwd()`` based resolution is preserved.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# PyInstaller sets ``sys.frozen`` when running inside a frozen bundle.
_FROZEN: bool = getattr(sys, "frozen", False)


def is_frozen() -> bool:
    """Return True when running inside a PyInstaller bundle."""
    return _FROZEN


def bundle_root() -> Path:
    """Return the directory that contains the frozen executable, or cwd.

    In a PyInstaller --onedir build this is the directory that holds
    ``atlas-assistant.exe`` and the ``_internal/`` support folder.
    """
    if _FROZEN:
        return Path(sys.executable).resolve().parent
    return Path.cwd().resolve()


def resolve_user_data_path(relative: str | Path) -> Path:
    """Resolve a user-data path relative to the bundle root.

    This is used for:
    - ``.env``
    - ``atlas_settings.json``
    - ``atlas_memory.sqlite3``
    - ``diagnostics/``
    - ``atlas_audit.jsonl``

    The caller may still override these via environment variables.
    """
    p = Path(relative)
    if p.is_absolute():
        return p
    return bundle_root() / p


def env_file_path() -> Path:
    """Return the ``.env`` file path for the current runtime mode."""
    override = os.getenv("ATLAS_ENV_FILE")
    if override:
        return Path(override).resolve()
    return resolve_user_data_path(".env")
