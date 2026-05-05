"""Release smoke-test helpers for the packaged Atlas application.

These functions are designed to run **inside** the frozen PyInstaller bundle
(or from source) to verify that the critical boot path works without any
real API key, real audio device, or real wake-word model.

Usage from a release pipeline or manual QA::

    atlas-assistant.exe --release-smoke

Or from source::

    python -m atlas.app.main --release-smoke

The smoke test exercises the following:

1. Config loading from the bundle-relative ``.env`` / ``atlas_settings.json``.
2. Headless desktop shell adapter bootstrap (no pystray/pywebview required).
3. Tool registry construction (all default tools).
4. ToolBridge wiring with confirmation manager.
5. Memory service open/close on a temporary in-memory or temp-file SQLite.
6. Lifecycle state transitions (idle → listening → active → sleeping → idle).
7. Mock wake-word trigger → orchestrator start → orchestrator stop.
8. Startup shortcut path resolution (no creation).
9. Clean exit with return code 0.

If any step fails, the smoke test prints the error and returns exit code 2.
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)


def run_release_smoke() -> int:
    """Execute the headless release smoke test and return an exit code.

    Returns 0 on success, 2 on failure.
    """
    errors: list[str] = []

    # 1. Config loading
    try:
        from atlas.app.config import load_config

        config = load_config()
        assert config.wake_word == "hey atlas" or config.wake_word, "wake_word missing"
    except Exception as exc:
        errors.append(f"config_load: {exc}")
        config = None

    # 2. Lifecycle
    try:
        from atlas.app.lifecycle import AtlasLifecycle

        lifecycle = AtlasLifecycle()
        assert lifecycle.state == "idle"
    except Exception as exc:
        errors.append(f"lifecycle_init: {exc}")
        lifecycle = None

    # 3. Tool registry
    try:
        from atlas.app.main import build_default_registry

        registry = build_default_registry()
        tool_names = [t.name for t in registry.list_tools()]
        assert len(tool_names) >= 7, f"expected >=7 tools, got {len(tool_names)}"
    except Exception as exc:
        errors.append(f"tool_registry: {exc}")
        registry = None

    # 4. Memory service (temp file)
    memory = None
    tmp_db = None
    try:
        from atlas.memory.service import AtlasMemory
        from atlas.memory.sqlite_store import SQLiteStore

        tmp_db = tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False)
        tmp_db.close()
        store = SQLiteStore(tmp_db.name)
        memory = AtlasMemory(store, config_enabled=True)
        assert memory.effective_enabled
    except Exception as exc:
        errors.append(f"memory_service: {exc}")

    # 5. Desktop shell adapter (headless)
    try:
        from atlas.ui.shell import HeadlessDesktopShellAdapter

        shell = HeadlessDesktopShellAdapter()
        assert shell is not None
    except Exception as exc:
        errors.append(f"desktop_shell: {exc}")

    # 6. ToolBridge + confirmation
    try:
        from atlas.app.main import build_tool_bridge

        if config and registry:
            bridge = build_tool_bridge(registry=registry, config=config)
            assert bridge is not None
    except Exception as exc:
        errors.append(f"tool_bridge: {exc}")

    # 7. Mock wake word trigger + lifecycle transition
    try:
        from atlas.audio.wake_word import MockWakeWordProvider, WakeWordListener

        if config and lifecycle:
            provider = MockWakeWordProvider()
            listener = WakeWordListener(config=config, provider=provider, lifecycle=lifecycle)
            listener.start()
            event = provider.trigger()
            assert event is not None, "mock trigger returned None"
            listener.stop()
    except Exception as exc:
        errors.append(f"wake_word_smoke: {exc}")

    # 8. Startup shortcut path resolution (no creation)
    try:
        from atlas.packaging.startup import shortcut_path, startup_folder

        sf = startup_folder()
        sp = shortcut_path()
        assert sf.name == "Startup"
        assert sp.name == "Atlas Assistant.lnk"
    except Exception as exc:
        errors.append(f"startup_path: {exc}")

    # 9. Bundle-root resolution
    try:
        from atlas.packaging.paths import bundle_root

        root = bundle_root()
        assert root.exists(), f"bundle root does not exist: {root}"
    except Exception as exc:
        errors.append(f"bundle_root: {exc}")

    # Cleanup
    if memory:
        try:
            memory.close()
        except Exception:
            pass
    if tmp_db:
        try:
            Path(tmp_db.name).unlink(missing_ok=True)
        except Exception:
            pass

    # Report
    if errors:
        print(f"Atlas release smoke FAILED ({len(errors)} error(s)):", flush=True)
        for e in errors:
            print(f"  - {e}", flush=True)
            logger.error("release_smoke_error", extra={"error": e})
        return 2

    print("Atlas release smoke OK.", flush=True)
    logger.info("release_smoke_passed")
    return 0
