from __future__ import annotations

import json
from dataclasses import replace

from atlas.app.config import AtlasConfig
from atlas.app.lifecycle import AtlasLifecycle, AtlasState
from atlas.app.main import _bind_assistant_runtime_actions, _runtime_config_from_settings_result
from atlas.app.push_to_talk import PushToTalkState
from atlas.ui.assistant import (
    AssistantActivityItem,
    activity_items_from_records,
    build_assistant_window_view,
    render_assistant_window_html,
)
from atlas.ui.settings import HeadlessSettingsUI, SettingsController
from atlas.ui.shell import HeadlessDesktopShellAdapter, OptionalWindowsDesktopShellAdapter
from atlas.ui.status import TrayQuickAction, build_status_model
from atlas.ui.tray import TrayApp
from atlas.vision.context import ScreenContextObserver, ScreenContextSettings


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
        voice_input_mode="push_to_talk_hold",
    )


class FakePystrayModule:
    def __init__(self) -> None:
        self.icons = []
        module = self

        class Menu(tuple):
            def __new__(cls, *items):
                return super().__new__(cls, items)

        class MenuItem:
            def __init__(self, text, action=None, *, enabled=True, default=False) -> None:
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
    def __init__(self, title: str, html: str, width: int, height: int, js_api=None) -> None:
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


class FakeRealtimeClient:
    def __init__(self) -> None:
        self.connected = False


class FakeWakeWordListener:
    is_running = False


class FakePushToTalkController:
    def __init__(self) -> None:
        self.state = PushToTalkState.IDLE
        self.down_count = 0
        self.up_count = 0
        self.cancel_count = 0
        self.state_listener = None

    def handle_button_down(self) -> dict[str, object]:
        self.down_count += 1
        self.state = PushToTalkState.LISTENING
        return {"accepted": True, "state": self.state.value}

    def handle_button_up(self) -> dict[str, object]:
        self.up_count += 1
        self.state = PushToTalkState.AWAITING_RESPONSE
        return {"accepted": True, "state": self.state.value}

    def cancel(self) -> dict[str, object]:
        self.cancel_count += 1
        self.state = PushToTalkState.IDLE
        return {"accepted": True, "state": self.state.value}

    def set_state_listener(self, listener) -> None:
        self.state_listener = listener

    def emit_state(self, state: PushToTalkState) -> None:
        self.state = state
        if self.state_listener is not None:
            self.state_listener(state)


class FakeOrchestrator:
    def __init__(self) -> None:
        self.lifecycle = AtlasLifecycle()
        self.realtime_client = FakeRealtimeClient()
        self.wake_word_listener = FakeWakeWordListener()
        self.last_error = "Connection lost"
        self.latency_snapshot = {"reconnect_ms": 42}
        self.preconnect_count = 0
        self.start_count = 0

    def preconnect_realtime(self) -> bool:
        self.preconnect_count += 1
        self.realtime_client.connected = True
        self.last_error = None
        return True

    def start(self) -> bool:
        self.start_count += 1
        return True


def test_assistant_window_view_reads_status_latency_error_and_activity() -> None:
    status = build_status_model(
        state=AtlasState.ACTIVE,
        wake_word="hey atlas",
        realtime_connected=True,
        voice_input_mode="push_to_talk_hold",
        push_to_talk_state=PushToTalkState.LISTENING.value,
        model="gpt-realtime-1.5",
        realtime_latency={
            "session_connect_ms": 12,
            "first_audio_frame_ms": 34,
            "first_assistant_audio_ms": 56,
            "interruption_cutoff_ms": 78,
            "reconnect_ms": 90,
        },
        last_error="Recovered transport warning",
    )
    activity = (
        AssistantActivityItem("You", "Merhaba Atlas", "user"),
        AssistantActivityItem("Atlas", "Hazirim.", "assistant"),
    )

    view = build_assistant_window_view(status, activity_items=activity)
    html = render_assistant_window_html(view)

    assert view.state_tone == "error"
    assert view.current_state == "error"
    assert view.ptt_button_state == "listening"
    assert view.ptt_enabled is True
    assert view.ptt_active is True
    assert view.ptt_label == "Listening"
    assert view.selected_voice_mode == "push_to_talk_hold"
    assert view.selected_model_label == "GPT 1.5"
    assert view.connection_label == "Connected"
    assert view.preconnect_label == "Preconnected"
    assert [metric.metric_id for metric in view.latency_metrics] == [
        "session_connect_ms",
        "first_audio_frame_ms",
        "first_assistant_audio_ms",
        "interruption_cutoff_ms",
        "reconnect_ms",
    ]
    assert "session_connect_ms" in html
    assert "first_assistant_audio_ms" in html
    assert "GPT 1.5" in html
    assert "GPT Mini" in html
    assert "Voice Mode" in html
    assert 'data-voice-mode="wake_word"' in html
    assert 'data-ptt-state="listening"' in html
    assert "Merhaba Atlas" in html
    assert status.last_error == "Recovered transport warning"
    assert "Realtime connection failed. Check network and API key setup." in html


def test_assistant_window_exposes_ptt_off_toggle_manual_and_error_states() -> None:
    wake_status = build_status_model(
        state=AtlasState.LISTENING,
        wake_word="hey atlas",
        voice_input_mode="wake_word",
        push_to_talk_state=PushToTalkState.IDLE.value,
    )
    toggle_status = build_status_model(
        state=AtlasState.IDLE,
        wake_word="hey atlas",
        voice_input_mode="push_to_talk_toggle",
        push_to_talk_state=PushToTalkState.IDLE.value,
    )
    manual_status = build_status_model(
        state=AtlasState.IDLE,
        wake_word="hey atlas",
        voice_input_mode="manual",
        push_to_talk_state=PushToTalkState.IDLE.value,
    )
    error_status = build_status_model(
        state=AtlasState.IDLE,
        wake_word="hey atlas",
        voice_input_mode="push_to_talk_hold",
        push_to_talk_state=PushToTalkState.ERROR.value,
    )

    wake_view = build_assistant_window_view(wake_status)
    toggle_view = build_assistant_window_view(toggle_status)
    manual_view = build_assistant_window_view(manual_status)
    error_view = build_assistant_window_view(error_status)
    wake_html = render_assistant_window_html(wake_view)
    toggle_html = render_assistant_window_html(toggle_view)

    assert wake_view.ptt_button_state == "disabled"
    assert wake_view.ptt_interaction_mode == "off"
    assert wake_view.ptt_label == "PTT Off"
    assert 'data-ptt-state="disabled" disabled' in wake_html
    assert toggle_view.ptt_button_state == "idle"
    assert toggle_view.ptt_interaction_mode == "toggle"
    assert toggle_view.ptt_label == "Tap to Talk"
    assert 'const pttMode = "toggle";' in toggle_html
    assert 'ptt.addEventListener("click", pttToggle);' in toggle_html
    assert manual_view.ptt_button_state == "disabled"
    assert manual_view.ptt_interaction_mode == "manual"
    assert manual_view.ptt_label == "Manual"
    assert error_view.current_state == "error"
    assert error_view.ptt_button_state == "error"
    assert error_view.ptt_cancel_enabled is True
    assert error_status.message == "Push to talk needs attention"


def test_screen_context_indicator_reaches_status_tray_and_assistant_view() -> None:
    status = build_status_model(
        state=AtlasState.IDLE,
        wake_word="hey atlas",
        screen_context_enabled=True,
        screen_context_paused=True,
        screen_capture_provider="fake",
        screen_observe_interval_ms=750,
    )
    shell = HeadlessDesktopShellAdapter()
    tray = TrayApp(shell_adapter=shell)

    tray.sync_status(status)
    view = tray.show_assistant_window()
    html = render_assistant_window_html(view)
    actions = {action.action_id: action for action in tray.available_quick_actions()}

    assert tray.status.screen_context_label == "Screen context: paused"
    assert tray.status.screen_context_runtime_state == "paused"
    assert tray.status.screen_capture_provider == "fake"
    assert tray.status.screen_observe_interval_ms == 750
    assert actions[TrayQuickAction.PAUSE_SCREEN_CONTEXT.value].enabled is False
    assert actions[TrayQuickAction.RESUME_SCREEN_CONTEXT.value].enabled is True
    assert view.screen_context_label == "Screen context: paused"
    assert view.screen_context_runtime_state == "paused"
    assert view.screen_context_resume_enabled is True
    assert "Screen Context" in html
    assert "Screen context: paused" in html
    assert "Provider: fake;" in html
    assert "interval: 750 ms" in html
    assert 'id="screen-pause" type="button" disabled' in html
    assert 'id="screen-resume" type="button"' in html


def test_headless_assistant_window_opens_and_receives_status_sync() -> None:
    config = make_config()
    shell = HeadlessDesktopShellAdapter()
    tray = TrayApp(shell_adapter=shell)

    tray.sync_from_runtime(
        state=AtlasState.ACTIVE,
        config=config,
        realtime_connected=True,
        push_to_talk_state=PushToTalkState.LISTENING.value,
    )
    opened = tray.show_assistant_window(
        activity_items=(AssistantActivityItem("Session", "Started from test."),)
    )

    assert shell.assistant_views[-1] == opened
    assert shell.assistant_views[-1].state_label == "Push to talk listening"
    assert shell.assistant_views[-1].activity_feed[0].text == "Started from test."

    tray.sync_from_runtime(
        state=AtlasState.IDLE,
        config=config,
        realtime_connected=False,
        push_to_talk_state=PushToTalkState.IDLE.value,
    )

    assert shell.assistant_views[-1].state_label == "Idle"
    assert shell.assistant_views[-1].activity_feed[0].text == "Started from test."


def test_pywebview_assistant_window_is_single_window_and_forwards_callbacks() -> None:
    pystray = FakePystrayModule()
    webview = FakeWebviewModule()
    adapter = OptionalWindowsDesktopShellAdapter(
        pystray_module=pystray,
        webview_module=webview,
        icon_image_factory=lambda _status: object(),
        start_webview_threaded=False,
    )
    ptt_events = []
    screen_events = []
    shortcut_events = []
    retry_events = []
    saved_updates = []
    status = build_status_model(
        state=AtlasState.ACTIVE,
        wake_word="hey atlas",
        realtime_ready=True,
        voice_input_mode="push_to_talk_hold",
        push_to_talk_state=PushToTalkState.IDLE.value,
    )
    view = build_assistant_window_view(status)

    adapter.bind_assistant_push_to_talk_handlers(
        on_down=lambda: ptt_events.append("down") or {"accepted": True},
        on_up=lambda: ptt_events.append("up") or {"accepted": True},
        on_cancel=lambda: ptt_events.append("cancel") or {"accepted": True},
    )
    adapter.bind_settings_save_handler(
        lambda updates: (
            saved_updates.append(dict(updates)) or {"success": True, "saved_fields": dict(updates)}
        )
    )
    adapter.bind_quick_action_handler(
        lambda action_id: shortcut_events.append(action_id) or {"accepted": True}
    )
    adapter.bind_assistant_retry_handler(lambda: retry_events.append("retry") or {"success": True})
    adapter.bind_assistant_screen_context_handlers(
        on_pause=lambda: screen_events.append("pause") or {"success": True},
        on_resume=lambda: screen_events.append("resume") or {"success": True},
    )

    adapter.start()
    adapter.show_assistant_window(view)
    adapter.show_assistant_window(view)
    window = webview.windows[0]

    down = window.js_api.ptt_down()
    up = window.js_api.ptt_up()
    cancel = window.js_api.ptt_cancel()
    model = window.js_api.select_model_preset("gpt_1_5")
    voice = window.js_api.select_voice_mode("push_to_talk_toggle")
    screen_pause = window.js_api.pause_screen_context()
    screen_resume = window.js_api.resume_screen_context()
    shortcut = window.js_api.open_shortcut(TrayQuickAction.OPEN_SETTINGS.value)
    retry = window.js_api.retry_recovery()
    adapter.sync_status(
        build_status_model(
            state=AtlasState.ACTIVE,
            wake_word="hey atlas",
            realtime_connected=True,
            voice_input_mode="push_to_talk_hold",
        )
    )

    assert len(webview.windows) == 1
    assert webview.starts == 1
    assert window.title == "Atlas"
    assert len(window.loaded_html) == 2
    assert down["success"] is True
    assert up["success"] is True
    assert cancel["success"] is True
    assert ptt_events == ["down", "up", "cancel"]
    assert model["success"] is True
    assert voice["success"] is True
    assert screen_pause["success"] is True
    assert screen_resume["success"] is True
    assert screen_events == ["pause", "resume"]
    assert saved_updates == [
        {"model_preset": "gpt_1_5"},
        {"voice_input_mode": "push_to_talk_toggle", "push_to_talk_toggle": True},
    ]
    assert shortcut["success"] is True
    assert shortcut_events == [TrayQuickAction.OPEN_SETTINGS.value]
    assert retry["success"] is True
    assert retry_events == ["retry"]
    assert "Connected" in window.html


def test_assistant_model_segment_saves_through_settings_controller(tmp_path) -> None:
    settings_path = tmp_path / "atlas_settings.json"
    config = make_config(str(settings_path))
    settings_ui = HeadlessSettingsUI()
    controller = SettingsController(config, ui=settings_ui)
    tray = TrayApp(
        shell_adapter=HeadlessDesktopShellAdapter(),
        settings_ui=settings_ui,
        settings_controller=controller,
    )
    tray.sync_from_runtime(state=AtlasState.IDLE, config=config)

    result = tray.select_assistant_model_preset("gpt_1_5")
    document = json.loads(settings_path.read_text(encoding="utf-8"))

    assert result.success is True
    assert result.saved_fields == {"model_preset": "gpt_1_5"}
    assert document["settings"]["model_preset"] == "gpt_1_5"
    assert tray.status.selected_model == "gpt-realtime-1.5"
    assert tray.status.selected_model_preset == "gpt_1_5"
    assert tray.status.selected_model_label == "GPT 1.5"
    assert settings_ui.saved_events[-1] == {"model_preset": "gpt_1_5"}


def test_assistant_voice_mode_saves_without_secret_fields(tmp_path) -> None:
    settings_path = tmp_path / "atlas_settings.json"
    config = make_config(str(settings_path))
    settings_ui = HeadlessSettingsUI()
    controller = SettingsController(config, ui=settings_ui)
    tray = TrayApp(
        shell_adapter=HeadlessDesktopShellAdapter(),
        settings_ui=settings_ui,
        settings_controller=controller,
    )
    tray.sync_from_runtime(
        state=AtlasState.IDLE,
        config=config,
        push_to_talk_state=PushToTalkState.LISTENING.value,
    )

    result = tray.select_assistant_voice_mode("wake_word")
    document = json.loads(settings_path.read_text(encoding="utf-8"))

    assert result.success is True
    assert result.saved_fields == {
        "voice_input_mode": "wake_word",
        "push_to_talk_toggle": False,
    }
    assert document["settings"]["voice_input_mode"] == "wake_word"
    assert document["settings"]["push_to_talk_toggle"] is False
    assert "OPENAI_API_KEY" not in document["settings"]
    assert tray.status.voice_input_mode == "wake_word"
    assert tray.status.push_to_talk_state == "idle"
    assert tray.status.push_to_talk_active is False


def test_assistant_voice_mode_save_can_update_runtime_config_without_secrets(tmp_path) -> None:
    settings_path = tmp_path / "atlas_settings.json"
    config = make_config(str(settings_path))
    settings_ui = HeadlessSettingsUI()
    controller = SettingsController(config, ui=settings_ui)
    tray = TrayApp(
        shell_adapter=HeadlessDesktopShellAdapter(),
        settings_ui=settings_ui,
        settings_controller=controller,
    )
    saved_results = []
    tray.add_settings_saved_listener(saved_results.append)

    result = tray.select_assistant_voice_mode("push_to_talk_toggle")
    runtime_config = _runtime_config_from_settings_result(config, result)
    document = json.loads(settings_path.read_text(encoding="utf-8"))

    assert saved_results == [result]
    assert runtime_config.voice_input_mode == "push_to_talk_toggle"
    assert runtime_config.push_to_talk_toggle is True
    assert runtime_config.openai_api_key is None
    assert "OPENAI_API_KEY" not in json.dumps(document)


def test_activity_feed_surfaces_last_tool_and_action_result() -> None:
    class Record:
        def __init__(self, kind: str, payload: dict[str, object]) -> None:
            self.kind = kind
            self.payload = payload

    activity = activity_items_from_records(
        (
            Record("session_started", {"input_source": "wake_word"}),
            Record("tool_result", {"output": {"message": "Chrome aciliyor"}}),
        )
    )
    status = build_status_model(state=AtlasState.LISTENING, wake_word="hey atlas")
    view = build_assistant_window_view(status, activity_items=activity)
    html = render_assistant_window_html(view)

    assert view.last_action_result == "Tool: Chrome aciliyor"
    assert "Last Action" in html
    assert "Chrome aciliyor" in html


def test_main_assistant_runtime_binding_connects_ptt_and_retry_to_runtime() -> None:
    config = make_config()
    shell = HeadlessDesktopShellAdapter()
    tray = TrayApp(shell_adapter=shell)
    orchestrator = FakeOrchestrator()
    ptt = FakePushToTalkController()
    screen_observer = ScreenContextObserver(settings=ScreenContextSettings(enabled=True))
    tray.sync_from_runtime(
        state=AtlasState.ACTIVE,
        config=config,
        push_to_talk_state=ptt.state.value,
        last_error=orchestrator.last_error,
    )

    _bind_assistant_runtime_actions(
        tray,
        config=config,
        orchestrator=orchestrator,
        push_to_talk_controller=ptt,
        screen_context_observer=screen_observer,
    )

    down = shell.assistant_ptt_down_handler()
    up = shell.assistant_ptt_up_handler()
    cancel = shell.assistant_ptt_cancel_handler()
    screen_pause = shell.assistant_screen_pause_handler()
    paused_after_action = screen_observer.paused
    screen_resume = shell.assistant_screen_resume_handler()
    retry = shell.assistant_retry_handler()
    tray.show_assistant_window()
    ptt.emit_state(PushToTalkState.ERROR)

    assert down["accepted"] is True
    assert up["accepted"] is True
    assert cancel["accepted"] is True
    assert screen_pause["success"] is True
    assert paused_after_action is True
    assert screen_observer.paused is False
    assert screen_resume["success"] is True
    assert ptt.down_count == 1
    assert ptt.up_count == 1
    assert ptt.cancel_count == 1
    assert retry["success"] is True
    assert retry["connected"] is False
    assert retry["last_error"] is None
    assert orchestrator.preconnect_count == 0
    assert orchestrator.start_count == 1
    assert shell.status_snapshots[-1].push_to_talk_state == "error"
    assert shell.assistant_views[-1].current_state == "error"


def test_manual_assistant_retry_preconnects_only_when_debug_preconnect_enabled() -> None:
    config = replace(
        make_config(),
        openai_api_key="local-test-key",
        realtime_enabled=True,
        realtime_mock_mode=False,
        realtime_preconnect=True,
        voice_input_mode="manual",
    )
    shell = HeadlessDesktopShellAdapter()
    tray = TrayApp(shell_adapter=shell)
    orchestrator = FakeOrchestrator()
    ptt = FakePushToTalkController()

    _bind_assistant_runtime_actions(
        tray,
        config=config,
        orchestrator=orchestrator,
        push_to_talk_controller=ptt,
    )

    retry = shell.assistant_retry_handler()

    assert retry["success"] is True
    assert retry["connected"] is True
    assert orchestrator.preconnect_count == 1
    assert orchestrator.start_count == 0
