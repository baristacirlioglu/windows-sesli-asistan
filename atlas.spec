# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Atlas assistant — Windows --onedir bundle.

Build command::

    pyinstaller atlas.spec --noconfirm

This produces a ``dist/atlas-assistant/`` folder containing:
  - ``atlas-assistant.exe``  (the frozen entry point)
  - ``_internal/``           (Python runtime + dependencies)

User-mutable files (.env, atlas_settings.json, atlas_memory.sqlite3,
diagnostics/) are NOT baked into the bundle — they live next to the .exe
and are resolved at runtime via ``atlas.packaging.paths``.
"""

from pathlib import Path
import importlib.util

block_cipher = None
project_root = Path(SPECPATH)
vosk_spec = importlib.util.find_spec("vosk")
vosk_package_dir = Path(vosk_spec.origin).parent if vosk_spec and vosk_spec.origin else None
vosk_binaries = (
    [(str(path), "vosk") for path in vosk_package_dir.glob("*.dll")]
    if vosk_package_dir
    else []
)

a = Analysis(
    [str(project_root / "atlas" / "app" / "main.py")],
    pathex=[str(project_root)],
    binaries=vosk_binaries,
    datas=[
        # Ship .env.example so the user has a template next to the .exe
        (str(project_root / ".env.example"), "."),
    ],
    hiddenimports=[
        # Subpackages that PyInstaller may not discover via static analysis
        "atlas.app",
        "atlas.app.config",
        "atlas.app.lifecycle",
        "atlas.app.logging_config",
        "atlas.app.orchestration",
        "atlas.app.settings",
        "atlas.audio",
        "atlas.audio.devices",
        "atlas.audio.microphone",
        "atlas.audio.pipeline",
        "atlas.audio.speaker",
        "atlas.audio.wake_word",
        "vosk",
        "atlas.memory",
        "atlas.memory.service",
        "atlas.memory.sqlite_store",
        "atlas.memory.preferences",
        "atlas.memory.command_history",
        "atlas.memory.conversation_summary",
        "atlas.memory.personalization",
        "atlas.packaging",
        "atlas.packaging.paths",
        "atlas.packaging.smoke",
        "atlas.packaging.startup",
        "atlas.realtime",
        "atlas.realtime.client",
        "atlas.realtime.tool_bridge",
        "atlas.safety",
        "atlas.safety.audit",
        "atlas.safety.confirmation",
        "atlas.safety.masking",
        "atlas.safety.policies",
        "atlas.tools",
        "atlas.tools.app_launcher",
        "atlas.tools.browser",
        "atlas.tools.filesystem",
        "atlas.tools.memory",
        "atlas.tools.powershell",
        "atlas.tools.registry",
        "atlas.tools.schemas",
        "atlas.tools.screen",
        "atlas.tools.whatsapp",
        "atlas.tools.youtube",
        "atlas.ui",
        "atlas.ui.confirmation",
        "atlas.ui.diagnostics",
        "atlas.ui.memory",
        "atlas.ui.settings",
        "atlas.ui.shell",
        "atlas.ui.status",
        "atlas.ui.tray",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Optional deps — not bundled by default
        "openwakeword",
        "pystray",
        "pywebview",
        # Heavy scientific stack — sounddevice is included but numpy/scipy
        # should only be pulled in if sounddevice actually needs them
        "matplotlib",
        "tkinter",
        "PIL",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="atlas-assistant",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,  # Keep console for now — tray mode can switch to windowed later
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="atlas-assistant",
)
