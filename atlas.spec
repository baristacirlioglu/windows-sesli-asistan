# ruff: noqa: F821
"""PyInstaller spec for Atlas assistant - Windows --onedir bundle.

Build command::

    pyinstaller atlas.spec --noconfirm

This produces ``dist/atlas-assistant/`` with ``atlas-assistant.exe`` and the
``_internal/`` runtime folder. User-mutable files are not baked into the bundle
and are not written next to the .exe by default; frozen releases resolve .env,
settings, memory, logs, telemetry and diagnostics through ``atlas.packaging.paths``
to the current user's Atlas data directory.
"""

import importlib.util
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

block_cipher = None
project_root = Path(SPECPATH)
vosk_spec = importlib.util.find_spec("vosk")
vosk_package_dir = Path(vosk_spec.origin).parent if vosk_spec and vosk_spec.origin else None
vosk_binaries = (
    [(str(path), "vosk") for path in vosk_package_dir.glob("*.dll")]
    if vosk_package_dir
    else []
)


def module_exists(name):
    return importlib.util.find_spec(name) is not None


optional_hiddenimports = ["vosk"] if vosk_spec else []
optional_excludes = ["openwakeword"]

if module_exists("pystray"):
    optional_hiddenimports += collect_submodules("pystray")
else:
    optional_excludes.append("pystray")

if module_exists("webview"):
    optional_hiddenimports += collect_submodules("webview")
    if module_exists("pythonnet"):
        optional_hiddenimports += collect_submodules("pythonnet")
    if module_exists("clr_loader"):
        optional_hiddenimports += collect_submodules("clr_loader")
else:
    optional_excludes += ["pywebview", "webview"]

if module_exists("PIL"):
    optional_hiddenimports += collect_submodules("PIL")
else:
    optional_excludes.append("PIL")

a = Analysis(
    [str(project_root / "atlas" / "app" / "main.py")],
    pathex=[str(project_root)],
    binaries=vosk_binaries,
    datas=[
        # Ship .env.example so the user has a template in the bundle folder.
        (str(project_root / ".env.example"), "."),
    ],
    hiddenimports=[
        # Subpackages that PyInstaller may not discover via static analysis.
        "atlas.app",
        "atlas.app.config",
        "atlas.app.control_plane",
        "atlas.app.errors",
        "atlas.app.lifecycle",
        "atlas.app.logging_config",
        "atlas.app.orchestration",
        "atlas.app.push_to_talk",
        "atlas.app.settings",
        "atlas.app.telemetry",
        "atlas.audio",
        "atlas.audio.devices",
        "atlas.audio.health",
        "atlas.audio.microphone",
        "atlas.audio.pipeline",
        "atlas.audio.speaker",
        "atlas.audio.wake_word",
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
        "atlas.realtime.events",
        "atlas.realtime.latency",
        "atlas.realtime.session",
        "atlas.realtime.tool_bridge",
        "atlas.safety",
        "atlas.safety.audit",
        "atlas.safety.confirmation",
        "atlas.safety.masking",
        "atlas.safety.policies",
        "atlas.tools",
        "atlas.tools.app_launcher",
        "atlas.tools.browser",
        "atlas.tools.controlled_actions",
        "atlas.tools.desktop_automation",
        "atlas.tools.filesystem",
        "atlas.tools.memory",
        "atlas.tools.powershell",
        "atlas.tools.registry",
        "atlas.tools.schemas",
        "atlas.tools.screen",
        "atlas.tools.system_control",
        "atlas.tools.whatsapp",
        "atlas.tools.youtube",
        "atlas.ui",
        "atlas.ui.assistant",
        "atlas.ui.confirmation",
        "atlas.ui.diagnostics",
        "atlas.ui.memory",
        "atlas.ui.settings",
        "atlas.ui.shell",
        "atlas.ui.status",
        "atlas.ui.tray",
    ]
    + optional_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=optional_excludes
    + [
        # Optional wake-word stack is not bundled by default.
        # Heavy scientific stack - sounddevice is included but numpy/scipy
        # should only be pulled in if sounddevice actually needs them.
        "numpy",
        "scipy",
        "pandas",
        "openpyxl",
        "pytest",
        "py",
        "pygments",
        "matplotlib",
        "tkinter",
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
    console=True,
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
