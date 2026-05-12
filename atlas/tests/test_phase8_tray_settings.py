from __future__ import annotations

import json
from datetime import UTC, datetime

from atlas.app.config import AtlasConfig, load_config
from atlas.app.lifecycle import AtlasLifecycle, AtlasState
from atlas.app.main import build_desktop_shell_adapter, build_tool_bridge, build_tray_app
from atlas.app.settings import SETTINGS_SCHEMA_VERSION, write_persistent_settings
from atlas.audio.devices import (
    AudioDeviceCatalog,
    AudioDeviceDirection,
    AudioDeviceViewModel,
    HeadlessAudioDeviceEnumerator,
)
from atlas.memory.service import AtlasMemory
from atlas.memory.sqlite_store import SQLiteStore
from atlas.safety.confirmation import ConfirmationManager
from atlas.safety.risk import RiskLevel
from atlas.tools.memory import MemoryTool
from atlas.tools.registry import ToolRegistry
from atlas.ui.diagnostics import (
    DiagnosticExporter,
    DiagnosticExportLimits,
    DiagnosticExportResult,
    DiagnosticSourceResult,
    build_diagnostic_export_plan,
)
from atlas.ui.memory import HeadlessMemoryUI
from atlas.ui.settings import (
    HeadlessSettingsUI,
    SettingsController,
    build_settings_shell_layout,
    render_settings_shell_html,
)
from atlas.ui.shell import (
    PHASE8_DESKTOP_SHELL_DECISION,
    DesktopShellBackend,
    HeadlessDesktopShellAdapter,
    OptionalWindowsDesktopShellAdapter,
    create_desktop_shell_adapter,
)
from atlas.ui.status import TrayIndicator, TrayQuickAction, build_status_model
from atlas.ui.tray import TrayApp


def make_config(settings_path: str = "atlas_settings.json") -> AtlasConfig:
    return AtlasConfig(
        openai_api_key=None,
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        confirm_high_risk=True,
        settings_path=settings_path,
    )


class FakePystrayModule:
    def __init__(self) -> None:
        self.icons = []
        module = self

        class Menu(tuple):
            def __new__(cls, *items):
                return super().__new__(cls, items)

        class MenuItem:
            def __init__(
                self,
                text,
                action=None,
                *,
                enabled=True,
                default=False,
            ) -> None:
                self.text = text
                self.action = action
                self.enabled = enabled
                self.default = default

        class Icon:
            def __init__(self, name, icon, title, menu) -> None:
                self.name = name
                self.icon = icon
                self.title = title
                self.menu = menu
                self.detached = False
                self.stopped = False
                self.menu_updates = 0
                self.notifications = []
                module.icons.append(self)

            def run_detached(self) -> None:
                self.detached = True

            def stop(self) -> None:
                self.stopped = True

            def update_menu(self) -> None:
                self.menu_updates += 1

            def notify(self, message, *, title=None) -> None:
                self.notifications.append((title, message))

        self.Menu = Menu
        self.MenuItem = MenuItem
        self.Icon = Icon


class FakeWindow:
    def __init__(
        self,
        title: str,
        html: str,
        width: int,
        height: int,
        js_api=None,
    ) -> None:
        self.title = title
        self.html = html
        self.width = width
        self.height = height
        self.js_api = js_api
        self.loaded_html = []

    def load_html(self, html: str) -> None:
        self.loaded_html.append(html)
        self.html = html


class FakeWebviewModule:
    def __init__(self) -> None:
        self.windows = []
        self.starts = 0

    def create_window(self, title, *, html, width, height, js_api=None):
        window = FakeWindow(title, html, width, height, js_api=js_api)
        self.windows.append(window)
        return window

    def start(self, *, debug=False) -> None:
        self.starts += 1
        self.debug = debug


def confirmation_result(
    manager: ConfirmationManager,
    decision: str,
    action_id: str,
) -> dict[str, object]:
    confirmation_decision = (
        manager.approve(action_id) if decision == "approve" else manager.cancel(action_id)
    )
    status = confirmation_decision.status.value
    return {
        "success": status in {"approved", "cancelled"},
        "message": f"Confirmation {status}.",
        "data": {"confirmation_status": status},
    }


def test_persisted_settings_override_dotenv_but_not_process_env(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ATLAS_MODEL", raising=False)
    monkeypatch.delenv("ATLAS_MODEL_PRESET", raising=False)
    settings_path = tmp_path / "atlas_settings.json"
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            (
                f"ATLAS_SETTINGS_PATH={settings_path}",
                "ATLAS_MODEL=gpt-realtime-mini",
                "ATLAS_MEMORY_ENABLED=true",
                "ATLAS_AUDIO_INPUT_DEVICE=Dotenv Mic",
            )
        ),
        encoding="utf-8",
    )
    write_persistent_settings(
        settings_path,
        {
            "model_preset": "gpt_1_5",
            "memory_enabled": False,
            "audio_input_device": "Settings Mic",
            "confirmation_timeout_seconds": 45,
            "screen_context_enabled": True,
            "screen_capture_provider": "fake",
            "screen_observe_interval_ms": 750,
            "screen_max_frame_bytes": 4096,
            "screen_max_text_blocks": 7,
            "screen_max_metadata_items": 12,
        },
    )

    config = load_config(env_file)

    assert config.model == "gpt-realtime-1.5"
    assert config.model_preset == "gpt_1_5"
    assert config.memory_enabled is False
    assert config.audio_input_device == "Settings Mic"
    assert config.confirmation_timeout_seconds == 45
    assert config.screen_context_enabled is True
    assert config.screen_capture_provider == "fake"
    assert config.screen_observe_interval_ms == 750
    assert config.screen_max_frame_bytes == 4096
    assert config.screen_max_text_blocks == 7
    assert config.screen_max_metadata_items == 12

    monkeypatch.setenv("ATLAS_MODEL", "process-model")

    process_override = load_config(env_file)

    assert process_override.model == "process-model"
    assert process_override.model_preset is None


def test_load_config_reads_desktop_shell_selection_without_secrets(
    tmp_path,
    monkeypatch,
) -> None:
    for key in (
        "ATLAS_DESKTOP_SHELL_BACKEND",
        "ATLAS_DESKTOP_SHELL_FALLBACK_TO_HEADLESS",
    ):
        monkeypatch.delenv(key, raising=False)
    settings_path = tmp_path / "atlas_settings.json"
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            (
                f"ATLAS_SETTINGS_PATH={settings_path}",
                "ATLAS_DESKTOP_SHELL_BACKEND=headless",
                "ATLAS_DESKTOP_SHELL_FALLBACK_TO_HEADLESS=false",
            )
        ),
        encoding="utf-8",
    )
    write_persistent_settings(
        settings_path,
        {
            "desktop_shell_backend": "pystray_pywebview",
            "desktop_shell_fallback_to_headless": True,
            "OPENAI_API_KEY": "sk-should-not-load",
        },
    )

    config = load_config(env_file)

    assert config.desktop_shell_backend == "pystray_pywebview"
    assert config.desktop_shell_fallback_to_headless is True
    assert config.openai_api_key is None

    monkeypatch.setenv("ATLAS_DESKTOP_SHELL_BACKEND", "headless")

    process_override = load_config(env_file)

    assert process_override.desktop_shell_backend == "headless"


def test_settings_controller_saves_supported_non_secret_settings(tmp_path) -> None:
    settings_path = tmp_path / "atlas_settings.json"
    config = make_config(str(settings_path))
    ui = HeadlessSettingsUI()
    controller = SettingsController(config, ui=ui)

    result = controller.save(
        {
            "model_preset": "gpt_1_5",
            "voice_input_mode": "push_to_talk_toggle",
            "push_to_talk_hotkey": "ctrl+shift+space",
            "push_to_talk_toggle": True,
            "wake_word_provider": "openwakeword",
            "audio_input_device": "Fake Microphone",
            "audio_output_device": "Fake Speaker",
            "memory_enabled": False,
            "confirm_high_risk": False,
            "confirmation_timeout_seconds": 60,
            "diagnostic_max_total_bytes": 4096,
            "screen_context_enabled": True,
            "screen_capture_provider": "fake",
            "screen_observe_interval_ms": 750,
            "screen_max_frame_bytes": 8192,
            "screen_max_text_blocks": 8,
            "screen_max_metadata_items": 16,
            "desktop_shell_backend": "pystray_pywebview",
        }
    )
    document = json.loads(settings_path.read_text(encoding="utf-8"))

    assert result.success is True
    assert ui.latest_view is not None
    assert ui.latest_view.model == "gpt-realtime-1.5"
    assert ui.latest_view.model_preset == "gpt_1_5"
    assert ui.latest_view.voice_input_mode == "push_to_talk_toggle"
    assert ui.latest_view.push_to_talk_toggle is True
    assert ui.latest_view.wake_word_provider == "openwakeword"
    assert ui.latest_view.screen_context_enabled is True
    assert ui.latest_view.screen_capture_provider == "fake"
    assert ui.latest_view.screen_observe_interval_ms == 750
    assert ui.latest_view.screen_max_frame_bytes == 8192
    assert ui.latest_view.screen_max_text_blocks == 8
    assert ui.latest_view.screen_max_metadata_items == 16
    assert document["schema_version"] == SETTINGS_SCHEMA_VERSION
    assert "OPENAI_API_KEY" not in json.dumps(document)
    assert document["settings"]["model_preset"] == "gpt_1_5"
    assert document["settings"]["voice_input_mode"] == "push_to_talk_toggle"
    assert document["settings"]["push_to_talk_hotkey"] == "ctrl+shift+space"
    assert document["settings"]["push_to_talk_toggle"] is True
    assert document["settings"]["memory_enabled"] is False
    assert document["settings"]["confirm_high_risk"] is False
    assert document["settings"]["screen_context_enabled"] is True
    assert document["settings"]["screen_capture_provider"] == "fake"
    assert document["settings"]["screen_observe_interval_ms"] == 750
    assert document["settings"]["screen_max_frame_bytes"] == 8192
    assert document["settings"]["screen_max_text_blocks"] == 8
    assert document["settings"]["screen_max_metadata_items"] == 16
    assert document["settings"]["desktop_shell_backend"] == "pystray_pywebview"


def test_settings_view_includes_deterministic_audio_device_catalog(tmp_path) -> None:
    settings_path = tmp_path / "atlas_settings.json"
    catalog = AudioDeviceCatalog(
        input_devices=(
            AudioDeviceViewModel(
                device_id="mic-1",
                name="Studio Mic",
                direction=AudioDeviceDirection.INPUT,
                max_input_channels=1,
            ),
        ),
        output_devices=(
            AudioDeviceViewModel(
                device_id="speaker-1",
                name="Desk Speakers",
                direction=AudioDeviceDirection.OUTPUT,
                max_output_channels=2,
            ),
        ),
    )
    controller = SettingsController(
        make_config(str(settings_path)),
        device_enumerator=HeadlessAudioDeviceEnumerator(catalog),
    )

    view = controller.load_view()

    assert view.audio_input_devices[0].device_id == "mic-1"
    assert view.audio_output_devices[0].name == "Desk Speakers"
    assert view.audio_device_error is None


def test_settings_shell_layout_exposes_devices_and_memory_privacy_tabs(tmp_path) -> None:
    catalog = AudioDeviceCatalog(
        input_devices=(
            AudioDeviceViewModel(
                device_id="mic-1",
                name="Studio Mic",
                direction=AudioDeviceDirection.INPUT,
                max_input_channels=1,
                is_default=True,
            ),
        ),
        output_devices=(
            AudioDeviceViewModel(
                device_id="speaker-1",
                name="Desk Speakers",
                direction=AudioDeviceDirection.OUTPUT,
                max_output_channels=2,
            ),
        ),
    )
    controller = SettingsController(
        make_config(str(tmp_path / "atlas_settings.json")),
        device_enumerator=HeadlessAudioDeviceEnumerator(catalog),
    )

    view = controller.load_view()
    layout = build_settings_shell_layout(view)
    html = render_settings_shell_html(view)
    general_controls = {control.control_id: control for control in layout.tabs[0].controls}

    assert [tab.tab_id for tab in layout.tabs] == [
        "general",
        "devices",
        "memory_privacy",
        "screen_context",
        "diagnostics",
    ]
    assert general_controls["model_preset"].control_type == "select"
    assert ("gpt_1_5", "GPT 1.5") in general_controls["model_preset"].options
    assert general_controls["voice_input_mode"].control_type == "select"
    assert 'name="model_preset"' in html
    assert 'name="voice_input_mode"' in html
    assert "Studio Mic" in html
    assert "Desk Speakers" in html
    assert 'data-tab-panel="memory_privacy"' in html
    assert 'data-tab-panel="screen_context"' in html
    assert 'name="screen_context_enabled"' in html
    assert 'name="screen_capture_provider"' in html
    assert "Fake provider only in Phase 23." in html
    assert "View Snapshot" in html
    assert "Delete All Memory" in html
    assert "Confirm high risk actions" not in html
    assert "Per-file byte limit" in html


def test_settings_controller_rejects_unknown_provider_without_writing(tmp_path) -> None:
    settings_path = tmp_path / "atlas_settings.json"
    controller = SettingsController(make_config(str(settings_path)))

    result = controller.save({"wake_word_provider": "internet_provider"})

    assert result.success is False
    assert not settings_path.exists()


def test_settings_controller_rejects_unsupported_model_preset_without_writing(tmp_path) -> None:
    settings_path = tmp_path / "atlas_settings.json"
    controller = SettingsController(make_config(str(settings_path)))

    result = controller.save({"model_preset": "gpt_unbounded"})

    assert result.success is False
    assert not settings_path.exists()


def test_settings_controller_rejects_secret_and_unsupported_fields(tmp_path) -> None:
    settings_path = tmp_path / "atlas_settings.json"
    controller = SettingsController(make_config(str(settings_path)))

    secret_result = controller.save({"OPENAI_API_KEY": "sk-should-not-save"})
    unsupported_result = controller.save({"unsupported_setting": "value"})

    assert secret_result.success is False
    assert unsupported_result.success is False
    assert not settings_path.exists()


def test_tray_status_tracks_lifecycle_and_exposes_quick_actions() -> None:
    config = make_config()
    lifecycle = AtlasLifecycle()
    tray = TrayApp()
    last_error: str | None = None
    listener_running = False

    tray.bind_lifecycle(
        lifecycle,
        config,
        wake_word_listening=lambda: listener_running,
        last_error=lambda: last_error,
    )

    listener_running = True
    lifecycle.start_wake_word_listening()

    assert tray.status.indicator is TrayIndicator.LISTENING
    assert tray.status.wake_word_listening is True
    assert tray.status.voice_input_mode == "wake_word"
    assert tray.status.selected_model_label == "GPT Mini"
    assert tray.status.realtime_ready is True
    assert tray.status.message == "Listening for 'hey atlas'"
    assert tray.trigger_quick_action(TrayQuickAction.SLEEP.value).accepted is True
    assert tray.trigger_quick_action(TrayQuickAction.WAKE.value).accepted is False

    lifecycle.wake_word_detected()

    assert tray.status.indicator is TrayIndicator.ACTIVE

    last_error = "Fake transport failed"
    tray.sync_from_runtime(state=lifecycle.state, config=config, last_error=last_error)

    assert tray.status.indicator is TrayIndicator.ERROR
    assert tray.status.last_error == "Fake transport failed"


def test_tray_status_exposes_screen_context_indicator_and_controls() -> None:
    config = AtlasConfig(
        openai_api_key=None,
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        screen_context_enabled=True,
        screen_capture_provider="fake",
        screen_observe_interval_ms=750,
    )
    tray = TrayApp()

    tray.sync_from_runtime(state=AtlasState.IDLE, config=config, screen_context_paused=False)
    running_actions = {action.action_id: action for action in tray.available_quick_actions()}

    assert tray.status.screen_context_label == "Screen context: on"
    assert tray.status.screen_context_runtime_state == "running"
    assert running_actions[TrayQuickAction.PAUSE_SCREEN_CONTEXT.value].enabled is True
    assert running_actions[TrayQuickAction.RESUME_SCREEN_CONTEXT.value].enabled is False

    tray.sync_from_runtime(state=AtlasState.IDLE, config=config, screen_context_paused=True)
    paused_actions = {action.action_id: action for action in tray.available_quick_actions()}

    assert tray.status.screen_context_label == "Screen context: paused"
    assert tray.status.screen_context_runtime_state == "paused"
    assert paused_actions[TrayQuickAction.PAUSE_SCREEN_CONTEXT.value].enabled is False
    assert paused_actions[TrayQuickAction.RESUME_SCREEN_CONTEXT.value].enabled is True


def test_desktop_shell_boundary_stays_headless_until_optional_windows_adapter() -> None:
    shell = create_desktop_shell_adapter()
    assert isinstance(shell, HeadlessDesktopShellAdapter)
    assert shell.backend_id == DesktopShellBackend.HEADLESS.value
    assert PHASE8_DESKTOP_SHELL_DECISION.tray_library == "pystray"
    assert PHASE8_DESKTOP_SHELL_DECISION.window_library == "pywebview"

    tray = TrayApp(shell_adapter=shell)
    tray.start()
    tray.sync_from_runtime(state=AtlasState.LISTENING, config=make_config())
    tray.stop()

    assert shell.running is False
    assert shell.status_snapshots[-1].indicator is TrayIndicator.LISTENING


def test_bootstrap_shell_backend_selection_falls_back_when_optional_deps_missing(
    monkeypatch,
) -> None:
    monkeypatch.setattr("atlas.ui.shell.importlib.util.find_spec", lambda _name: None)
    config = AtlasConfig(
        openai_api_key=None,
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        confirm_high_risk=True,
        desktop_shell_backend=DesktopShellBackend.PYSTRAY_PYWEBVIEW.value,
        desktop_shell_fallback_to_headless=True,
    )

    adapter = build_desktop_shell_adapter(config)
    tray = build_tray_app(config)

    assert isinstance(adapter, HeadlessDesktopShellAdapter)
    assert isinstance(tray.shell_adapter, HeadlessDesktopShellAdapter)


def test_optional_windows_adapter_syncs_status_and_quick_action_menu() -> None:
    pystray = FakePystrayModule()
    webview = FakeWebviewModule()
    requested_actions = []
    adapter = OptionalWindowsDesktopShellAdapter(
        quick_action_handler=requested_actions.append,
        pystray_module=pystray,
        webview_module=webview,
        icon_image_factory=lambda _status: object(),
        start_webview_threaded=False,
    )

    adapter.start()
    status = build_status_model(
        state=AtlasState.LISTENING,
        wake_word="hey atlas",
        wake_word_listening=True,
    )
    adapter.sync_status(status)
    icon = pystray.icons[0]

    assert adapter.running is True
    assert icon.detached is True
    assert icon.title == "Atlas - Listening for 'hey atlas'"
    assert icon.menu_updates == 1

    sleep_item = next(item for item in icon.menu if item.text == "Sleep")
    wake_item = next(item for item in icon.menu if item.text == "Wake")
    screen_item = next(item for item in icon.menu if item.text == "Screen context: off")

    assert sleep_item.enabled is True
    assert wake_item.enabled is False
    assert screen_item.enabled is False

    sleep_item.action(icon, sleep_item)

    assert requested_actions == [TrayQuickAction.SLEEP.value]

    adapter.stop()

    assert icon.stopped is True
    assert adapter.running is False


def test_optional_windows_adapter_limits_settings_and_diagnostic_windows(tmp_path) -> None:
    pystray = FakePystrayModule()
    webview = FakeWebviewModule()
    adapter = OptionalWindowsDesktopShellAdapter(
        pystray_module=pystray,
        webview_module=webview,
        icon_image_factory=lambda _status: object(),
        start_webview_threaded=False,
    )
    view = SettingsController(make_config(str(tmp_path / "atlas_settings.json"))).load_view()

    adapter.start()
    adapter.show_settings(view)
    adapter.show_settings(view)

    assert webview.starts == 1
    assert len(webview.windows) == 1
    assert webview.windows[0].title == "Atlas Settings"
    assert len(webview.windows[0].loaded_html) == 1
    assert "memory_privacy" in webview.windows[0].html

    result = adapter.show_diagnostic_export_result
    result(
        DiagnosticExportResult(
            success=True,
            export_path=str(tmp_path / "bundle.json"),
            package_location=str(tmp_path),
            log_count=1,
            included_bytes=20,
            truncated=False,
            source_count=2,
            included_source_ids=("audit_log",),
            missing_source_ids=("missing_log",),
            truncated_source_ids=("audit_log",),
            source_results=(
                DiagnosticSourceResult(
                    source_id="audit_log",
                    label="Audit log",
                    path=str(tmp_path / "audit.jsonl"),
                    enabled=True,
                    exists=True,
                    included=True,
                    missing=False,
                    truncated=True,
                    included_bytes=20,
                    original_bytes=200,
                ),
                DiagnosticSourceResult(
                    source_id="missing_log",
                    label="Missing log",
                    path=str(tmp_path / "missing.log"),
                    enabled=True,
                    exists=False,
                    included=False,
                    missing=True,
                    truncated=False,
                ),
            ),
        )
    )
    diagnostic_detail_html = webview.windows[1].html
    result(
        DiagnosticExportResult(
            success=False,
            export_path=str(tmp_path / "bundle.json"),
            package_location=str(tmp_path),
            log_count=0,
            included_bytes=0,
            truncated=False,
            error="write failed",
        )
    )

    assert len(webview.windows) == 2
    assert webview.windows[1].title == "Atlas Diagnostics"
    assert len(webview.windows[1].loaded_html) == 1
    assert "Source summary" in diagnostic_detail_html
    assert "Included sources" in diagnostic_detail_html
    assert "Missing sources" in diagnostic_detail_html
    assert "included, truncated" in diagnostic_detail_html
    assert "audit_log" in diagnostic_detail_html
    assert "missing_log" in diagnostic_detail_html
    assert "Truncated sources" in diagnostic_detail_html
    assert pystray.icons[0].notifications[-1][1] == "Diagnostics export failed: write failed"


def test_pywebview_settings_save_callback_persists_through_controller(tmp_path) -> None:
    settings_path = tmp_path / "atlas_settings.json"
    pystray = FakePystrayModule()
    webview = FakeWebviewModule()
    adapter = OptionalWindowsDesktopShellAdapter(
        pystray_module=pystray,
        webview_module=webview,
        icon_image_factory=lambda _status: object(),
        start_webview_threaded=False,
    )
    settings_ui = HeadlessSettingsUI()
    controller = SettingsController(make_config(str(settings_path)), ui=settings_ui)
    tray = TrayApp(
        shell_adapter=adapter,
        settings_ui=settings_ui,
        settings_controller=controller,
    )

    adapter.start()
    tray.show_settings(make_config(str(settings_path)))
    result = webview.windows[0].js_api.save_settings(
        {
            "model_preset": "gpt_1_5",
            "voice_input_mode": "push_to_talk_hold",
            "memory_enabled": False,
            "desktop_shell_backend": "pystray_pywebview",
        }
    )
    document = json.loads(settings_path.read_text(encoding="utf-8"))

    assert result["success"] is True
    assert (
        result["message"]
        == "Settings saved: model_preset, voice_input_mode, memory_enabled, desktop_shell_backend"
    )
    assert document["settings"]["model_preset"] == "gpt_1_5"
    assert document["settings"]["voice_input_mode"] == "push_to_talk_hold"
    assert document["settings"]["memory_enabled"] is False
    assert document["settings"]["desktop_shell_backend"] == "pystray_pywebview"
    assert settings_ui.saved_events[-1]["memory_enabled"] is False
    assert webview.windows[0].loaded_html


def test_memory_privacy_callback_applies_high_risk_actions_without_confirmation(
    tmp_path,
) -> None:
    pystray = FakePystrayModule()
    webview = FakeWebviewModule()
    adapter = OptionalWindowsDesktopShellAdapter(
        pystray_module=pystray,
        webview_module=webview,
        icon_image_factory=lambda _status: object(),
        start_webview_threaded=False,
    )
    memory_ui = HeadlessMemoryUI()
    memory = AtlasMemory(SQLiteStore(":memory:"))
    memory.set_preference("preferred_language", "Turkish")
    registry = ToolRegistry([MemoryTool(memory, ui=memory_ui)])
    tray = TrayApp(shell_adapter=adapter, memory_ui=memory_ui)
    bridge = build_tool_bridge(
        registry=registry,
        config=make_config(str(tmp_path / "atlas_settings.json")),
        confirmation_ui=tray,
    )
    tray.bind_memory_action_handler(
        lambda action_id, payload: bridge.handle_tool_call(
            {"name": "memory.manage", "arguments": {**payload, "action": action_id}}
        )
    )

    adapter.start()
    adapter.show_settings(SettingsController(make_config()).load_view())
    view_result = webview.windows[0].js_api.memory_action("view", {"limit": 1})
    memory_window = next(
        window for window in webview.windows if window.title == "Atlas Memory Privacy"
    )
    memory_view_html = memory_window.html
    disable_result = webview.windows[0].js_api.memory_action("disable", {})
    delete_all_result = webview.windows[0].js_api.memory_action("delete_all", {})

    assert view_result["success"] is True
    assert memory_ui.latest_view is not None
    assert "Preferences" in memory_view_html
    assert "length" in memory_view_html
    assert "Command History" in memory_view_html
    assert "No command history saved." in memory_view_html
    assert "preferred_language" in memory_view_html
    assert disable_result["success"] is True
    assert disable_result["pending_confirmation_id"] is None
    assert delete_all_result["success"] is True
    assert delete_all_result["pending_confirmation_id"] is None
    assert memory.effective_enabled is False
    assert memory.get_preference("preferred_language") is None
    assert tray.pending_confirmations == {}
    assert all(window.title != "Atlas Confirmation" for window in webview.windows)


def test_shutdown_quick_action_runs_without_confirmation() -> None:
    config = make_config()
    lifecycle = AtlasLifecycle()
    pystray = FakePystrayModule()
    webview = FakeWebviewModule()
    adapter = OptionalWindowsDesktopShellAdapter(
        pystray_module=pystray,
        webview_module=webview,
        icon_image_factory=lambda _status: object(),
        start_webview_threaded=False,
    )
    tray = TrayApp(shell_adapter=adapter)
    confirmation_manager = ConfirmationManager(ui=tray)

    tray.bind_lifecycle(lifecycle, config)
    tray.bind_confirmation_action_handler(
        lambda decision, action_id: (
            tray.confirm_quick_action(
                action_id,
                confirmation_manager,
            )
            if decision == "approve"
            else tray.cancel_quick_action(action_id, confirmation_manager)
        )
    )
    adapter.start()

    event = tray.handle_quick_action(
        TrayQuickAction.SHUTDOWN.value,
        config=config,
        confirmation_manager=confirmation_manager,
        on_shutdown_confirmed=lifecycle.shutdown,
    )

    assert event.accepted is True
    assert event.requires_confirmation is False
    assert event.pending_confirmation_id is None
    assert lifecycle.state is AtlasState.SHUTTING_DOWN
    assert tray.status.indicator is TrayIndicator.SHUTTING_DOWN
    assert tray.pending_confirmations == {}
    assert all(window.title != "Atlas Confirmation" for window in webview.windows)


def test_confirmation_window_lists_pending_actions_and_closes_clearly() -> None:
    pystray = FakePystrayModule()
    webview = FakeWebviewModule()
    adapter = OptionalWindowsDesktopShellAdapter(
        pystray_module=pystray,
        webview_module=webview,
        icon_image_factory=lambda _status: object(),
        start_webview_threaded=False,
    )
    tray = TrayApp(shell_adapter=adapter)
    manager = ConfirmationManager(
        ui=tray,
        clock=lambda: datetime(2026, 5, 5, 9, 3, tzinfo=UTC),
    )
    tray.bind_confirmation_action_handler(
        lambda decision, action_id: confirmation_result(manager, decision, action_id)
    )

    adapter.start()
    first = manager.create_pending_action(
        "memory.manage",
        {"action": "disable"},
        RiskLevel.HIGH,
        "Disable memory.",
        timeout_seconds=60,
    )
    second = manager.create_pending_action(
        "tray.quick_action.shutdown",
        {"action": "shutdown"},
        RiskLevel.HIGH,
        "Shutdown Atlas.",
        timeout_seconds=60,
    )
    confirmation_window = next(
        window for window in webview.windows if window.title == "Atlas Confirmation"
    )

    assert "Pending actions" in confirmation_window.html
    assert "2 pending" in confirmation_window.html
    assert first.action_id in confirmation_window.html
    assert second.action_id in confirmation_window.html

    cancel = confirmation_window.js_api.cancel_confirmation(first.action_id)

    assert cancel["success"] is True
    assert "Confirmation cancelled" in confirmation_window.html
    assert "1 pending" in confirmation_window.html
    assert second.action_id in confirmation_window.html
    assert first.action_id not in tray.pending_confirmations

    approve = confirmation_window.js_api.approve_confirmation(second.action_id)

    assert approve["success"] is True
    assert "Confirmation approved" in confirmation_window.html
    assert "No pending confirmations remain." in confirmation_window.html
    assert not tray.pending_confirmations


def test_optional_windows_adapter_fake_shell_smoke_contract_covers_core_flows(
    tmp_path,
) -> None:
    pystray = FakePystrayModule()
    webview = FakeWebviewModule()
    adapter = OptionalWindowsDesktopShellAdapter(
        pystray_module=pystray,
        webview_module=webview,
        icon_image_factory=lambda _status: object(),
        start_webview_threaded=False,
    )
    config = make_config(str(tmp_path / "atlas_settings.json"))
    settings_ui = HeadlessSettingsUI()
    controller = SettingsController(config, ui=settings_ui)
    tray = TrayApp(
        shell_adapter=adapter,
        settings_ui=settings_ui,
        settings_controller=controller,
    )
    manager = ConfirmationManager(
        ui=tray,
        clock=lambda: datetime(2026, 5, 5, 9, 4, tzinfo=UTC),
    )
    tray.bind_confirmation_action_handler(
        lambda decision, action_id: confirmation_result(manager, decision, action_id)
    )
    tray.bind_memory_action_handler(
        lambda action_id, _payload: {
            "success": True,
            "message": f"Memory action applied: {action_id}",
            "data": {
                "snapshot": {
                    "status": {"effective_enabled": True},
                    "preferences": [],
                    "command_history": [],
                    "conversation_summaries": [],
                }
            },
        }
    )

    adapter.start()
    tray.sync_from_runtime(
        state=AtlasState.LISTENING,
        config=config,
        wake_word_listening=True,
    )
    tray.show_settings(config)
    settings_window = next(window for window in webview.windows if window.title == "Atlas Settings")
    save = settings_window.js_api.save_settings({"model_preset": "gpt_1_5"})
    memory = settings_window.js_api.memory_action("view", {"limit": 1})
    tray.show_diagnostic_export_result(
        DiagnosticExportResult(
            success=True,
            export_path=str(tmp_path / "bundle.json"),
            package_location=str(tmp_path),
            log_count=0,
            included_bytes=0,
            truncated=False,
            source_count=1,
            included_source_ids=("runtime_log",),
            source_results=(
                DiagnosticSourceResult(
                    source_id="runtime_log",
                    label="Runtime log",
                    path=str(tmp_path / "atlas.log"),
                    enabled=True,
                    exists=True,
                    included=True,
                    missing=False,
                    truncated=False,
                    included_bytes=0,
                    original_bytes=0,
                ),
            ),
        )
    )
    pending = manager.create_pending_action(
        "tray.quick_action.shutdown",
        {"action": "shutdown"},
        RiskLevel.HIGH,
        "Shutdown Atlas.",
        timeout_seconds=60,
    )
    confirmation_window = next(
        window for window in webview.windows if window.title == "Atlas Confirmation"
    )
    confirmation_html = confirmation_window.html
    approval = confirmation_window.js_api.approve_confirmation(pending.action_id)

    assert adapter.running is True
    assert webview.starts == 1
    assert pystray.icons[0].title == "Atlas - Listening for 'hey atlas'"
    assert save["success"] is True
    assert memory["success"] is True
    assert adapter.memory_action_results[-1][1]["success"] is True
    assert any(window.title == "Atlas Memory Privacy" for window in webview.windows)
    assert any(window.title == "Atlas Diagnostics" for window in webview.windows)
    assert "No preferences saved." in next(
        window.html for window in webview.windows if window.title == "Atlas Memory Privacy"
    )
    assert "Source summary" in next(
        window.html for window in webview.windows if window.title == "Atlas Diagnostics"
    )
    assert "Pending actions" in confirmation_html
    assert approval["success"] is True
    assert adapter.closed_confirmations[-1] == (pending.action_id, "approved")


def test_diagnostic_export_is_bounded_and_masks_sensitive_log_content(tmp_path) -> None:
    log_path = tmp_path / "atlas.log"
    export_path = tmp_path / "diagnostics" / "bundle.json"
    log_path.write_text(
        "start\napi_key=sk-testsecret123\n" + ("A" * 200) + "\nBearer abcdefghijklmnopqrstuvwxyz\n",
        encoding="utf-8",
    )
    exporter = DiagnosticExporter(
        limits=DiagnosticExportLimits(max_files=1, max_file_bytes=128, max_total_bytes=160),
        clock=lambda: datetime(2026, 5, 5, 9, 0, tzinfo=UTC),
    )

    result = exporter.export(
        output_path=export_path,
        log_paths=[log_path],
        status={"state": AtlasState.ACTIVE.value, "api_key": "sk-testsecret123"},
        settings={"model": "gpt-realtime-mini", "token": "secret-token-value"},
    )
    payload = json.loads(export_path.read_text(encoding="utf-8"))
    serialized = json.dumps(payload, sort_keys=True)

    assert result.success is True
    assert result.truncated is True
    assert result.source_count == 1
    assert result.included_source_ids == ("log_1",)
    assert result.truncated_source_ids == ("log_1",)
    assert result.source_results[0].truncated is True
    assert result.included_bytes <= 160
    assert payload["schema_version"] == "atlas.diagnostics.v1"
    assert payload["created_at_utc"] == "2026-05-05T09:00:00Z"
    assert "sk-testsecret123" not in serialized
    assert "secret-token-value" not in serialized
    assert payload["status"]["api_key"] == "[REDACTED]"
    assert payload["settings"]["token"] == "[REDACTED]"


def test_diagnostic_plan_discovers_sources_and_uses_package_location(tmp_path) -> None:
    app_log = tmp_path / "app.log"
    audit_log = tmp_path / "atlas.audit.jsonl"
    extra_log = tmp_path / "atlas.log"
    export_dir = tmp_path / "packages"
    app_log.write_text("app log event\n", encoding="utf-8")
    audit_log.write_text("audit event\n", encoding="utf-8")
    extra_log.write_text("runtime event\n", encoding="utf-8")
    config = AtlasConfig(
        openai_api_key=None,
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        log_path=str(app_log),
        confirm_high_risk=True,
        audit_log_path=str(audit_log),
        diagnostic_export_path=str(export_dir),
    )

    plan = build_diagnostic_export_plan(
        config,
        clock=lambda: datetime(2026, 5, 5, 9, 1, tzinfo=UTC),
        extra_log_paths=[extra_log],
    )
    exporter = DiagnosticExporter(
        limits=plan.limits, clock=lambda: datetime(2026, 5, 5, 9, 1, tzinfo=UTC)
    )
    result = exporter.export(output_path=plan.export_path, log_sources=plan.log_sources)

    assert plan.package_location == str(export_dir)
    assert plan.export_path.endswith("atlas-diagnostics-20260505T090100Z.json")
    assert [source.source_id for source in plan.log_sources] == [
        "app_log",
        "audit_log",
        "extra_log_1",
    ]
    assert result.success is True
    assert result.package_location == str(export_dir)
    assert [source.source_id for source in result.source_results] == [
        "app_log",
        "audit_log",
        "extra_log_1",
    ]
    assert result.source_results[0].included is True


def test_diagnostic_quick_action_exports_runtime_status_settings_and_logs(tmp_path) -> None:
    app_log = tmp_path / "app.log"
    audit_log = tmp_path / "atlas.audit.jsonl"
    runtime_log = tmp_path / "atlas.log"
    export_dir = tmp_path / "diagnostics"
    app_log.write_text("app event\n", encoding="utf-8")
    audit_log.write_text("audit token=super-secret-value\n", encoding="utf-8")
    runtime_log.write_text("runtime ok\n", encoding="utf-8")
    config = AtlasConfig(
        openai_api_key=None,
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        log_path=str(app_log),
        confirm_high_risk=True,
        audit_log_path=str(audit_log),
        diagnostic_export_path=str(export_dir),
        settings_path=str(tmp_path / "atlas_settings.json"),
    )
    shell = HeadlessDesktopShellAdapter()
    tray = TrayApp(shell_adapter=shell)
    settings_view = SettingsController(config).load_view()
    tray.sync_from_runtime(
        state=AtlasState.ACTIVE,
        config=config,
        realtime_connected=True,
        wake_word_listening=False,
    )

    event = tray.handle_quick_action(
        TrayQuickAction.EXPORT_DIAGNOSTICS.value,
        config=config,
        settings_view=settings_view,
        extra_log_paths=[runtime_log],
        clock=lambda: datetime(2026, 5, 5, 9, 2, tzinfo=UTC),
    )

    assert event.accepted is True
    assert tray.diagnostic_export_plans[-1].export_path.endswith(
        "atlas-diagnostics-20260505T090200Z.json"
    )
    assert shell.diagnostic_results[-1].success is True

    payload = json.loads((export_dir / "atlas-diagnostics-20260505T090200Z.json").read_text())
    serialized = json.dumps(payload, sort_keys=True)

    assert payload["status"]["indicator"] == TrayIndicator.ACTIVE.value
    assert payload["status"]["realtime_connected"] is True
    assert payload["settings"]["model"] == "gpt-realtime-mini"
    assert [source["source_id"] for source in payload["log_sources"]] == [
        "app_log",
        "audit_log",
        "extra_log_1",
    ]
    assert shell.diagnostic_results[-1].source_count == 3
    assert shell.diagnostic_results[-1].included_source_ids == (
        "app_log",
        "audit_log",
        "extra_log_1",
    )
    assert "super-secret-value" not in serialized
