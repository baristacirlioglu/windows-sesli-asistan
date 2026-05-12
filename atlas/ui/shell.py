from __future__ import annotations

import importlib.util
import json
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, is_dataclass
from enum import StrEnum
from typing import Any, Protocol

from atlas.app.control_plane import normalize_voice_input_mode
from atlas.ui.assistant import (
    AssistantActivityItem,
    AssistantWindowViewModel,
    build_assistant_window_view,
    render_assistant_window_html,
)
from atlas.ui.confirmation import ConfirmationViewModel
from atlas.ui.diagnostics import DiagnosticExportResult, DiagnosticSourceResult
from atlas.ui.settings import SettingsSaveResult, SettingsViewModel, render_settings_shell_html
from atlas.ui.status import StatusModel

QuickActionHandler = Callable[[str], object]
SettingsSaveHandler = Callable[[dict[str, Any]], object]
MemoryActionHandler = Callable[[str, dict[str, Any]], object]
ConfirmationActionHandler = Callable[[str, str], object]
AssistantPttHandler = Callable[[], object]
AssistantRetryHandler = Callable[[], object]
AssistantScreenContextHandler = Callable[[], object]


class DesktopShellBackend(StrEnum):
    HEADLESS = "headless"
    PYSTRAY_PYWEBVIEW = "pystray_pywebview"


@dataclass(frozen=True)
class DesktopShellDecision:
    backend: DesktopShellBackend
    tray_library: str
    window_library: str
    dependency_policy: str
    rationale: tuple[str, ...]
    source_urls: tuple[str, ...]


PHASE8_DESKTOP_SHELL_DECISION = DesktopShellDecision(
    backend=DesktopShellBackend.PYSTRAY_PYWEBVIEW,
    tray_library="pystray",
    window_library="pywebview",
    dependency_policy=(
        "Keep both libraries optional and lazy-loaded until the first real Windows "
        "shell adapter lands."
    ),
    rationale=(
        "pystray gives a small system tray/menu surface that matches TrayApp quick actions.",
        "pywebview gives a native desktop window for settings, memory privacy and diagnostics.",
        "The existing headless UI contract remains the default deterministic adapter.",
    ),
    source_urls=(
        "https://pystray.readthedocs.io/en/latest/usage.html",
        "https://pywebview.idepy.com/en/guide/",
    ),
)


class DesktopShellUnavailable(RuntimeError):
    pass


class DesktopShellAdapter(Protocol):
    @property
    def backend_id(self) -> str:
        raise NotImplementedError

    def start(self) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def sync_status(self, status: StatusModel) -> None:
        raise NotImplementedError

    def show_assistant_window(self, view: AssistantWindowViewModel) -> None:
        raise NotImplementedError

    def show_settings(self, view: SettingsViewModel) -> None:
        raise NotImplementedError

    def show_memory_action_result(self, action_id: str, result: dict[str, Any]) -> None:
        raise NotImplementedError

    def show_diagnostic_export_result(self, result: DiagnosticExportResult) -> None:
        raise NotImplementedError

    def show_confirmation(self, confirmation: ConfirmationViewModel) -> None:
        raise NotImplementedError

    def close_confirmation(self, action_id: str, outcome: str) -> None:
        raise NotImplementedError

    def bind_assistant_push_to_talk_handlers(
        self,
        *,
        on_down: AssistantPttHandler,
        on_up: AssistantPttHandler,
        on_cancel: AssistantPttHandler | None = None,
    ) -> None:
        raise NotImplementedError

    def bind_assistant_retry_handler(self, handler: AssistantRetryHandler) -> None:
        raise NotImplementedError

    def bind_assistant_screen_context_handlers(
        self,
        *,
        on_pause: AssistantScreenContextHandler,
        on_resume: AssistantScreenContextHandler,
    ) -> None:
        raise NotImplementedError


@dataclass
class HeadlessDesktopShellAdapter:
    running: bool = False
    status_snapshots: list[StatusModel] = field(default_factory=list)
    assistant_views: list[AssistantWindowViewModel] = field(default_factory=list)
    settings_views: list[SettingsViewModel] = field(default_factory=list)
    memory_action_results: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    diagnostic_results: list[DiagnosticExportResult] = field(default_factory=list)
    pending_confirmations: dict[str, ConfirmationViewModel] = field(default_factory=dict)
    closed_confirmations: list[tuple[str, str]] = field(default_factory=list)
    assistant_ptt_down_handler: AssistantPttHandler | None = None
    assistant_ptt_up_handler: AssistantPttHandler | None = None
    assistant_ptt_cancel_handler: AssistantPttHandler | None = None
    assistant_retry_handler: AssistantRetryHandler | None = None
    assistant_screen_pause_handler: AssistantScreenContextHandler | None = None
    assistant_screen_resume_handler: AssistantScreenContextHandler | None = None

    @property
    def backend_id(self) -> str:
        return DesktopShellBackend.HEADLESS.value

    def start(self) -> None:
        self.running = True

    def stop(self) -> None:
        self.running = False

    def sync_status(self, status: StatusModel) -> None:
        self.status_snapshots.append(status)
        if self.assistant_views:
            latest_activity = self.assistant_views[-1].activity_feed
            self.assistant_views.append(
                build_assistant_window_view(status, activity_items=latest_activity)
            )

    def show_assistant_window(self, view: AssistantWindowViewModel) -> None:
        self.assistant_views.append(view)

    def show_settings(self, view: SettingsViewModel) -> None:
        self.settings_views.append(view)

    def show_memory_action_result(self, action_id: str, result: dict[str, Any]) -> None:
        self.memory_action_results.append((action_id, _json_safe(result)))

    def show_diagnostic_export_result(self, result: DiagnosticExportResult) -> None:
        self.diagnostic_results.append(result)

    def show_confirmation(self, confirmation: ConfirmationViewModel) -> None:
        self.pending_confirmations[confirmation.action_id] = confirmation

    def close_confirmation(self, action_id: str, outcome: str) -> None:
        self.pending_confirmations.pop(action_id, None)
        self.closed_confirmations.append((action_id, outcome))

    def bind_assistant_push_to_talk_handlers(
        self,
        *,
        on_down: AssistantPttHandler,
        on_up: AssistantPttHandler,
        on_cancel: AssistantPttHandler | None = None,
    ) -> None:
        self.assistant_ptt_down_handler = on_down
        self.assistant_ptt_up_handler = on_up
        self.assistant_ptt_cancel_handler = on_cancel

    def bind_assistant_retry_handler(self, handler: AssistantRetryHandler) -> None:
        self.assistant_retry_handler = handler

    def bind_assistant_screen_context_handlers(
        self,
        *,
        on_pause: AssistantScreenContextHandler,
        on_resume: AssistantScreenContextHandler,
    ) -> None:
        self.assistant_screen_pause_handler = on_pause
        self.assistant_screen_resume_handler = on_resume


@dataclass
class OptionalWindowsDesktopShellAdapter:
    decision: DesktopShellDecision = PHASE8_DESKTOP_SHELL_DECISION
    quick_action_handler: QuickActionHandler | None = None
    settings_save_handler: SettingsSaveHandler | None = None
    memory_action_handler: MemoryActionHandler | None = None
    confirmation_action_handler: ConfirmationActionHandler | None = None
    assistant_ptt_down_handler: AssistantPttHandler | None = None
    assistant_ptt_up_handler: AssistantPttHandler | None = None
    assistant_ptt_cancel_handler: AssistantPttHandler | None = None
    assistant_retry_handler: AssistantRetryHandler | None = None
    assistant_screen_pause_handler: AssistantScreenContextHandler | None = None
    assistant_screen_resume_handler: AssistantScreenContextHandler | None = None
    pystray_module: object | None = field(default=None, repr=False)
    webview_module: object | None = field(default=None, repr=False)
    icon_image_factory: Callable[[StatusModel | None], object | None] | None = field(
        default=None,
        repr=False,
    )
    start_webview_threaded: bool = True
    defer_webview_start: bool = False
    running: bool = False
    status_snapshots: list[StatusModel] = field(default_factory=list)
    assistant_window_open: bool = False
    settings_window_open: bool = False
    memory_result_window_open: bool = False
    diagnostic_result_window_open: bool = False
    confirmation_window_open: bool = False
    notification_messages: list[str] = field(default_factory=list)
    memory_action_results: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    pending_confirmations: dict[str, ConfirmationViewModel] = field(default_factory=dict)
    closed_confirmations: list[tuple[str, str]] = field(default_factory=list)
    _icon: object | None = field(default=None, init=False, repr=False)
    _assistant_window: object | None = field(default=None, init=False, repr=False)
    _settings_window: object | None = field(default=None, init=False, repr=False)
    _memory_result_window: object | None = field(default=None, init=False, repr=False)
    _diagnostic_result_window: object | None = field(default=None, init=False, repr=False)
    _confirmation_window: object | None = field(default=None, init=False, repr=False)
    _assistant_api: object | None = field(default=None, init=False, repr=False)
    _settings_api: object | None = field(default=None, init=False, repr=False)
    _confirmation_api: object | None = field(default=None, init=False, repr=False)
    _latest_status: StatusModel | None = field(default=None, init=False, repr=False)
    _assistant_activity_items: tuple[AssistantActivityItem, ...] = field(
        default_factory=tuple,
        init=False,
        repr=False,
    )
    _webview_started: bool = field(default=False, init=False, repr=False)
    _webview_thread: threading.Thread | None = field(default=None, init=False, repr=False)

    @property
    def backend_id(self) -> str:
        return self.decision.backend.value

    @property
    def missing_modules(self) -> tuple[str, ...]:
        module_names: list[str] = []
        if self.pystray_module is None:
            module_names.append("pystray")
        if self.webview_module is None:
            module_names.append("webview")
        return tuple(name for name in module_names if importlib.util.find_spec(name) is None)

    def start(self) -> None:
        missing = self.missing_modules
        if missing:
            joined = ", ".join(missing)
            raise DesktopShellUnavailable(f"Desktop shell libraries are not installed: {joined}")
        pystray = self._pystray()
        icon_class = pystray.Icon
        self._icon = icon_class(
            "atlas",
            self._create_icon_image(),
            self._status_title(),
            self._build_tray_menu(),
        )
        run_detached = getattr(self._icon, "run_detached", None)
        if callable(run_detached):
            run_detached()
        self.running = True

    def stop(self) -> None:
        if self._icon is not None:
            stop = getattr(self._icon, "stop", None)
            if callable(stop):
                stop()
        self._icon = None
        self.running = False
        self.assistant_window_open = False
        self.settings_window_open = False
        self.memory_result_window_open = False
        self.diagnostic_result_window_open = False
        self.confirmation_window_open = False

    def sync_status(self, status: StatusModel) -> None:
        self._latest_status = status
        self.status_snapshots.append(status)
        if self.assistant_window_open and self._assistant_window is not None:
            view = build_assistant_window_view(
                status,
                activity_items=self._assistant_activity_items,
            )
            self._load_window_html(
                self._assistant_window,
                render_assistant_window_html(view),
            )
        if self._icon is None:
            return
        self._icon.title = self._status_title()
        self._icon.menu = self._build_tray_menu()
        update_menu = getattr(self._icon, "update_menu", None)
        if callable(update_menu):
            update_menu()

    def show_assistant_window(self, view: AssistantWindowViewModel) -> None:
        webview = self._webview()
        html = render_assistant_window_html(view)
        self._assistant_activity_items = view.activity_feed
        if self._assistant_api is None:
            self._assistant_api = _AssistantWindowApi(self)
        if self.assistant_window_open and self._assistant_window is not None:
            if self._load_window_html(self._assistant_window, html):
                return
            return

        self._assistant_window = self._create_window(
            webview,
            title="Atlas",
            html=html,
            width=1120,
            height=760,
            js_api=self._assistant_api,
        )
        self.assistant_window_open = True
        self._attach_closed_handler(self._assistant_window, "assistant")
        self._ensure_webview_started(webview)

    def show_settings(self, view: SettingsViewModel) -> None:
        webview = self._webview()
        html = render_settings_shell_html(view)
        if self._settings_api is None:
            self._settings_api = _SettingsWindowApi(self)
        if self.settings_window_open and self._settings_window is not None:
            if self._load_window_html(self._settings_window, html):
                return
            return

        self._settings_window = self._create_window(
            webview,
            title="Atlas Settings",
            html=html,
            width=960,
            height=720,
            js_api=self._settings_api,
        )
        self.settings_window_open = True
        self._attach_closed_handler(self._settings_window, "settings")
        self._ensure_webview_started(webview)

    def show_memory_action_result(self, action_id: str, result: dict[str, Any]) -> None:
        safe_result = _json_safe(result)
        self.memory_action_results.append((action_id, safe_result))
        webview = self._webview()
        html = _render_memory_action_result_html(action_id, safe_result)
        if self.memory_result_window_open and self._memory_result_window is not None:
            if self._load_window_html(self._memory_result_window, html):
                return
            return

        self._memory_result_window = self._create_window(
            webview,
            title="Atlas Memory Privacy",
            html=html,
            width=760,
            height=620,
        )
        self.memory_result_window_open = True
        self._attach_closed_handler(self._memory_result_window, "memory")
        self._ensure_webview_started(webview)

    def show_diagnostic_export_result(self, result: DiagnosticExportResult) -> None:
        message = (
            f"Diagnostics exported to {result.export_path}"
            if result.success
            else f"Diagnostics export failed: {result.error or 'unknown error'}"
        )
        self.notification_messages.append(message)
        self._notify("Atlas diagnostics", message)

        webview = self._webview()
        html = _render_diagnostic_result_html(result)
        if self.diagnostic_result_window_open and self._diagnostic_result_window is not None:
            if self._load_window_html(self._diagnostic_result_window, html):
                return
            return

        self._diagnostic_result_window = self._create_window(
            webview,
            title="Atlas Diagnostics",
            html=html,
            width=720,
            height=420,
        )
        self.diagnostic_result_window_open = True
        self._attach_closed_handler(self._diagnostic_result_window, "diagnostics")
        self._ensure_webview_started(webview)

    def show_confirmation(self, confirmation: ConfirmationViewModel) -> None:
        self.pending_confirmations[confirmation.action_id] = confirmation
        webview = self._webview()
        html = _render_confirmation_html(
            confirmation,
            pending_confirmations=tuple(self.pending_confirmations.values()),
        )
        if self._confirmation_api is None:
            self._confirmation_api = _ConfirmationWindowApi(self)
        if self.confirmation_window_open and self._confirmation_window is not None:
            if self._load_window_html(self._confirmation_window, html):
                return
            return

        self._confirmation_window = self._create_window(
            webview,
            title="Atlas Confirmation",
            html=html,
            width=680,
            height=480,
            js_api=self._confirmation_api,
        )
        self.confirmation_window_open = True
        self._attach_closed_handler(self._confirmation_window, "confirmation")
        self._ensure_webview_started(webview)

    def close_confirmation(self, action_id: str, outcome: str) -> None:
        self.pending_confirmations.pop(action_id, None)
        self.closed_confirmations.append((action_id, outcome))
        if self._confirmation_window is not None:
            remaining = tuple(self.pending_confirmations.values())
            if remaining:
                next_confirmation = remaining[-1]
                html = _render_confirmation_html(
                    next_confirmation,
                    pending_confirmations=remaining,
                    result_message=f"Confirmation {outcome}: {action_id}",
                )
            else:
                html = _render_confirmation_closed_html(action_id, outcome)
            self._load_window_html(
                self._confirmation_window,
                html,
            )

    def bind_quick_action_handler(self, handler: QuickActionHandler) -> None:
        self.quick_action_handler = handler

    def bind_settings_save_handler(self, handler: SettingsSaveHandler) -> None:
        self.settings_save_handler = handler

    def bind_memory_action_handler(self, handler: MemoryActionHandler) -> None:
        self.memory_action_handler = handler

    def bind_confirmation_action_handler(self, handler: ConfirmationActionHandler) -> None:
        self.confirmation_action_handler = handler

    def bind_assistant_push_to_talk_handlers(
        self,
        *,
        on_down: AssistantPttHandler,
        on_up: AssistantPttHandler,
        on_cancel: AssistantPttHandler | None = None,
    ) -> None:
        self.assistant_ptt_down_handler = on_down
        self.assistant_ptt_up_handler = on_up
        self.assistant_ptt_cancel_handler = on_cancel

    def bind_assistant_retry_handler(self, handler: AssistantRetryHandler) -> None:
        self.assistant_retry_handler = handler

    def bind_assistant_screen_context_handlers(
        self,
        *,
        on_pause: AssistantScreenContextHandler,
        on_resume: AssistantScreenContextHandler,
    ) -> None:
        self.assistant_screen_pause_handler = on_pause
        self.assistant_screen_resume_handler = on_resume

    def _handle_settings_save(self, updates: dict[str, Any]) -> dict[str, Any]:
        if self.settings_save_handler is None:
            return {
                "success": False,
                "errors": {"settings": "settings save handler is not available"},
            }
        try:
            result = self.settings_save_handler(dict(updates))
        except Exception as exc:
            return {"success": False, "errors": {"settings": str(exc)}}
        return _settings_save_payload(result)

    def _handle_memory_action(self, action_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if self.memory_action_handler is None:
            return {
                "success": False,
                "error": "memory action handler is not available",
            }
        try:
            result = self.memory_action_handler(str(action_id), dict(payload))
        except Exception as exc:
            return {"success": False, "error": str(exc)}
        result_payload = _tool_result_payload(result)
        self.show_memory_action_result(action_id, result_payload)
        return result_payload

    def _handle_confirmation_action(self, decision: str, action_id: str) -> dict[str, Any]:
        if self.confirmation_action_handler is None:
            return {
                "success": False,
                "error": "confirmation action handler is not available",
            }
        normalized_decision = str(decision).strip().casefold()
        if normalized_decision not in {"approve", "cancel"}:
            return {"success": False, "error": "confirmation decision is not supported"}
        try:
            result = self.confirmation_action_handler(normalized_decision, str(action_id))
        except Exception as exc:
            return {"success": False, "error": str(exc)}
        return _tool_result_payload(result)

    def _handle_assistant_ptt(self, direction: str) -> dict[str, Any]:
        handlers = {
            "down": self.assistant_ptt_down_handler,
            "up": self.assistant_ptt_up_handler,
            "cancel": self.assistant_ptt_cancel_handler,
        }
        handler = handlers.get(direction)
        if handler is None:
            return {"success": False, "error": "push-to-talk handler is not available"}
        try:
            result = handler()
        except Exception as exc:
            return {"success": False, "error": str(exc)}
        return _action_result_payload(result)

    def _handle_assistant_model_preset(self, preset: str) -> dict[str, Any]:
        if not isinstance(preset, str) or not preset.strip():
            return {"success": False, "error": "model preset is required"}
        return self._handle_settings_save({"model_preset": preset.strip()})

    def _handle_assistant_voice_mode(self, mode: str) -> dict[str, Any]:
        if not isinstance(mode, str) or not mode.strip():
            return {"success": False, "error": "voice mode is required"}
        normalized = normalize_voice_input_mode(mode.strip(), default="")
        if not normalized:
            return {"success": False, "error": "voice mode is not supported"}
        return self._handle_settings_save(
            {
                "voice_input_mode": normalized,
                "push_to_talk_toggle": normalized == "push_to_talk_toggle",
            }
        )

    def _handle_assistant_shortcut(self, action_id: str) -> dict[str, Any]:
        if self.quick_action_handler is None:
            return {"success": False, "error": "shortcut handler is not available"}
        try:
            result = self.quick_action_handler(action_id)
        except Exception as exc:
            return {"success": False, "error": str(exc)}
        return _action_result_payload(result)

    def _handle_assistant_retry(self) -> dict[str, Any]:
        if self.assistant_retry_handler is None:
            return {"success": False, "error": "retry handler is not available"}
        try:
            result = self.assistant_retry_handler()
        except Exception as exc:
            return {"success": False, "error": str(exc)}
        return _action_result_payload(result)

    def _handle_assistant_screen_context(self, action: str) -> dict[str, Any]:
        handlers = {
            "pause": self.assistant_screen_pause_handler,
            "resume": self.assistant_screen_resume_handler,
        }
        handler = handlers.get(action)
        if handler is None:
            return {"success": False, "error": "screen context handler is not available"}
        try:
            result = handler()
        except Exception as exc:
            return {"success": False, "error": str(exc)}
        return _action_result_payload(result)

    def _pystray(self) -> object:
        if self.pystray_module is None:
            self.pystray_module = __import__("pystray")
        return self.pystray_module

    def _webview(self) -> object:
        if self.webview_module is None:
            self.webview_module = __import__("webview")
        return self.webview_module

    def _create_icon_image(self) -> object | None:
        if self.icon_image_factory is not None:
            return self.icon_image_factory(self._latest_status)
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            return None

        image = Image.new("RGBA", (64, 64), "#1f2937")
        draw = ImageDraw.Draw(image)
        draw.ellipse((12, 12, 52, 52), fill="#21a67a")
        draw.rectangle((28, 16, 36, 48), fill="#ffffff")
        return image

    def _build_tray_menu(self) -> object:
        pystray = self._pystray()
        menu_class = pystray.Menu
        item_class = pystray.MenuItem
        items: list[object] = [
            item_class(self._status_title(), self._noop, enabled=False),
        ]
        status = self._latest_status
        if status is not None:
            items.append(item_class(status.screen_context_label, self._noop, enabled=False))
        actions = status.quick_actions if status else ()
        for action in actions:
            items.append(
                item_class(
                    action.label,
                    self._menu_callback(action.action_id),
                    enabled=action.enabled,
                    default=action.action_id == "open_settings",
                )
            )
        return menu_class(*items)

    def _menu_callback(self, action_id: str) -> Callable[..., None]:
        def callback(*_: object) -> None:
            if self.quick_action_handler is not None:
                self.quick_action_handler(action_id)

        return callback

    def _status_title(self) -> str:
        if self._latest_status is None:
            return "Atlas - Idle"
        return f"Atlas - {self._latest_status.message}"

    def _notify(self, title: str, message: str) -> None:
        if self._icon is None:
            return
        notify = getattr(self._icon, "notify", None)
        if callable(notify):
            notify(message, title=title)

    def _create_window(
        self,
        webview: object,
        *,
        title: str,
        html: str,
        width: int,
        height: int,
        js_api: object | None = None,
    ) -> object:
        create_window = webview.create_window
        if js_api is None:
            return create_window(title, html=html, width=width, height=height)
        try:
            return create_window(title, html=html, width=width, height=height, js_api=js_api)
        except TypeError:
            return create_window(title, html=html, width=width, height=height)

    def _load_window_html(self, window: object, html: str) -> bool:
        load_html = getattr(window, "load_html", None)
        if not callable(load_html):
            return False
        load_html(html)
        return True

    def _attach_closed_handler(self, window: object, window_kind: str) -> None:
        events = getattr(window, "events", None)
        closed_event = getattr(events, "closed", None) if events is not None else None
        if closed_event is None or not hasattr(closed_event, "__iadd__"):
            return

        def closed() -> None:
            if window_kind == "assistant":
                self.assistant_window_open = False
                self._assistant_window = None
            elif window_kind == "settings":
                self.settings_window_open = False
                self._settings_window = None
            elif window_kind == "memory":
                self.memory_result_window_open = False
                self._memory_result_window = None
            elif window_kind == "diagnostics":
                self.diagnostic_result_window_open = False
                self._diagnostic_result_window = None
            else:
                self.confirmation_window_open = False
                self._confirmation_window = None

        try:
            closed_event += closed
        except Exception:
            return

    def _ensure_webview_started(self, webview: object) -> None:
        if self._webview_started:
            return
        start = getattr(webview, "start", None)
        if not callable(start):
            self._webview_started = True
            return
        if self.defer_webview_start:
            return
        self._webview_started = True
        if self.start_webview_threaded:
            self._webview_thread = threading.Thread(
                target=self._start_webview,
                args=(start,),
                daemon=True,
            )
            self._webview_thread.start()
            return
        self._start_webview(start)

    def run_webview_event_loop(self) -> None:
        if self._webview_started:
            return
        webview = self._webview()
        start = getattr(webview, "start", None)
        if not callable(start):
            self._webview_started = True
            return
        self._webview_started = True
        self._start_webview(start)

    def _start_webview(self, start: Callable[..., object]) -> None:
        try:
            start(debug=False)
        except TypeError:
            start()

    def _noop(self, *_: object) -> None:
        return None


@dataclass
class _AssistantWindowApi:
    adapter: OptionalWindowsDesktopShellAdapter

    def ptt_down(self) -> dict[str, Any]:
        return self.adapter._handle_assistant_ptt("down")

    def ptt_up(self) -> dict[str, Any]:
        return self.adapter._handle_assistant_ptt("up")

    def ptt_cancel(self) -> dict[str, Any]:
        return self.adapter._handle_assistant_ptt("cancel")

    def select_model_preset(self, preset: str) -> dict[str, Any]:
        return self.adapter._handle_assistant_model_preset(preset)

    def select_voice_mode(self, mode: str) -> dict[str, Any]:
        return self.adapter._handle_assistant_voice_mode(mode)

    def open_shortcut(self, action_id: str) -> dict[str, Any]:
        if not isinstance(action_id, str) or not action_id.strip():
            return {"success": False, "error": "shortcut action is required"}
        return self.adapter._handle_assistant_shortcut(action_id.strip())

    def retry_recovery(self) -> dict[str, Any]:
        return self.adapter._handle_assistant_retry()

    def pause_screen_context(self) -> dict[str, Any]:
        return self.adapter._handle_assistant_screen_context("pause")

    def resume_screen_context(self) -> dict[str, Any]:
        return self.adapter._handle_assistant_screen_context("resume")


@dataclass
class _SettingsWindowApi:
    adapter: OptionalWindowsDesktopShellAdapter

    def save_settings(self, updates: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(updates, dict):
            return {"success": False, "errors": {"settings": "updates must be an object"}}
        return self.adapter._handle_settings_save(updates)

    def memory_action(
        self, action_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        if not isinstance(action_id, str) or not action_id.strip():
            return {"success": False, "error": "memory action is required"}
        safe_payload = payload if isinstance(payload, dict) else {}
        return self.adapter._handle_memory_action(action_id.strip(), safe_payload)


@dataclass
class _ConfirmationWindowApi:
    adapter: OptionalWindowsDesktopShellAdapter

    def approve_confirmation(self, action_id: str) -> dict[str, Any]:
        if not isinstance(action_id, str) or not action_id.strip():
            return {"success": False, "error": "confirmation id is required"}
        return self.adapter._handle_confirmation_action("approve", action_id.strip())

    def cancel_confirmation(self, action_id: str) -> dict[str, Any]:
        if not isinstance(action_id, str) or not action_id.strip():
            return {"success": False, "error": "confirmation id is required"}
        return self.adapter._handle_confirmation_action("cancel", action_id.strip())


def create_desktop_shell_adapter(
    backend: DesktopShellBackend | str = DesktopShellBackend.HEADLESS,
    *,
    quick_action_handler: QuickActionHandler | None = None,
) -> DesktopShellAdapter:
    normalized = DesktopShellBackend(str(backend))
    if normalized is DesktopShellBackend.HEADLESS:
        return HeadlessDesktopShellAdapter()
    if normalized is DesktopShellBackend.PYSTRAY_PYWEBVIEW:
        return OptionalWindowsDesktopShellAdapter(quick_action_handler=quick_action_handler)
    raise DesktopShellUnavailable(f"Unsupported desktop shell backend: {backend}")


def _render_diagnostic_result_html(result: DiagnosticExportResult) -> str:
    status = "Exported" if result.success else "Failed"
    error = (
        f'<p class="banner failed">Error: {_escape_html(result.error or "unknown error")}</p>'
        if result.error
        else '<p class="banner success">Diagnostic bundle is ready.</p>'
    )
    source_summary = _render_diagnostic_source_summary(result)
    source_rows = _render_diagnostic_source_rows(result)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Atlas Diagnostics</title>
  <style>
    body {{ margin: 0; font-family: Segoe UI, Arial, sans-serif; color: #202124; }}
    main {{ padding: 20px; }}
    dl {{ display: grid; grid-template-columns: 160px 1fr; gap: 8px 12px; }}
    dt {{ font-weight: 600; }}
    section {{ margin-top: 18px; }}
    .banner {{ border: 1px solid #d8dde6; border-radius: 6px; padding: 10px 12px; }}
    .banner.success {{ background: #ecfdf5; border-color: #bbf7d0; }}
    .banner.failed {{ background: #fff1f2; border-color: #fecdd3; }}
    .summary-grid {{
      display: grid;
      grid-template-columns: repeat(4, minmax(120px, 1fr));
      gap: 8px;
      margin-top: 8px;
    }}
    .summary-item {{
      border: 1px solid #d8dde6;
      border-radius: 6px;
      padding: 8px 10px;
      background: #f8fafc;
    }}
    .summary-item strong {{ display: block; font-size: 20px; }}
    .summary-item span {{ color: #4b5563; }}
    .source-groups {{ display: grid; grid-template-columns: 160px 1fr; gap: 6px 12px; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 16px; }}
    th, td {{ border-bottom: 1px solid #d8dde6; padding: 7px 6px; text-align: left; }}
    th {{ font-weight: 600; }}
    td.path {{ word-break: break-all; }}
    .muted {{ color: #6b7280; }}
    .status {{ font-weight: 600; }}
    .status.included {{ color: #047857; }}
    .status.missing, .status.failed {{ color: #9f1239; }}
    .status.truncated {{ color: #9a3412; }}
  </style>
</head>
<body>
  <main>
    <h1>Diagnostics {status}</h1>
    {error}
    <dl>
      <dt>Package</dt><dd>{_escape_html(result.export_path)}</dd>
      <dt>Location</dt><dd>{_escape_html(result.package_location)}</dd>
      <dt>Logs</dt><dd>{result.log_count}</dd>
      <dt>Sources</dt><dd>{result.source_count}</dd>
      <dt>Included</dt><dd>{_escape_html(_join_ids(result.included_source_ids))}</dd>
      <dt>Missing</dt><dd>{_escape_html(_join_ids(result.missing_source_ids))}</dd>
      <dt>Truncated sources</dt><dd>{_escape_html(_join_ids(result.truncated_source_ids))}</dd>
      <dt>Included bytes</dt><dd>{result.included_bytes}</dd>
      <dt>Truncated</dt><dd>{str(result.truncated).lower()}</dd>
    </dl>
    {source_summary}
    <table>
      <thead>
        <tr>
          <th scope="col">Source</th>
          <th scope="col">Status</th>
          <th scope="col">Included</th>
          <th scope="col">Missing</th>
          <th scope="col">Truncated</th>
          <th scope="col">Bytes</th>
          <th scope="col">Path</th>
        </tr>
      </thead>
      <tbody>{source_rows}</tbody>
    </table>
  </main>
</body>
</html>
"""


def _render_memory_action_result_html(action_id: str, result: dict[str, Any]) -> str:
    success = bool(result.get("success"))
    pending_id = result.get("pending_confirmation_id")
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    snapshot = data.get("snapshot") if isinstance(data, dict) else None
    snapshot_section = _render_memory_snapshot(snapshot) if isinstance(snapshot, dict) else ""
    raw_payload = _escape_html(json.dumps(_json_safe(result), indent=2, sort_keys=True))
    pending = _escape_html(str(pending_id)) if pending_id else "none"
    status_text = _memory_result_status(success=success, pending_id=pending_id)
    banner = _render_memory_result_banner(status_text, pending_id)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Atlas Memory Privacy</title>
  <style>
    body {{ margin: 0; font-family: Segoe UI, Arial, sans-serif; color: #202124; }}
    main {{ padding: 20px; }}
    dl {{ display: grid; grid-template-columns: 160px 1fr; gap: 8px 12px; }}
    dt {{ font-weight: 600; }}
    section {{ margin-top: 18px; }}
    .banner {{ border: 1px solid #d8dde6; border-radius: 6px; padding: 10px 12px; }}
    .banner.pending {{ background: #fff7ed; border-color: #fed7aa; }}
    .banner.success {{ background: #ecfdf5; border-color: #bbf7d0; }}
    .banner.failed {{ background: #fff1f2; border-color: #fecdd3; }}
    pre {{ white-space: pre-wrap; overflow-wrap: anywhere; background: #f8fafc; padding: 12px; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 8px; }}
    th, td {{
      border-bottom: 1px solid #d8dde6;
      padding: 7px 6px;
      text-align: left;
      vertical-align: top;
    }}
    th {{ font-weight: 600; }}
    .empty {{
      color: #6b7280;
      background: #f8fafc;
      border: 1px solid #d8dde6;
      border-radius: 6px;
      padding: 10px 12px;
    }}
    .preview {{ overflow-wrap: anywhere; }}
    .meta {{ color: #6b7280; font-size: 13px; }}
  </style>
</head>
<body>
  <main>
    <h1>Memory Privacy Result</h1>
    {banner}
    <dl>
      <dt>Action</dt><dd>{_escape_html(action_id)}</dd>
      <dt>Status</dt><dd>{_escape_html(status_text)}</dd>
      <dt>Message</dt><dd>{_escape_html(str(result.get("message") or ""))}</dd>
      <dt>Pending confirmation</dt><dd>{pending}</dd>
      <dt>Error</dt><dd>{_escape_html(str(result.get("error") or "none"))}</dd>
    </dl>
    {snapshot_section}
    <section>
      <h2>Result Payload</h2>
      <pre>{raw_payload}</pre>
    </section>
  </main>
</body>
</html>
"""


def _render_memory_snapshot(snapshot: dict[str, Any]) -> str:
    status = snapshot.get("status") if isinstance(snapshot.get("status"), dict) else {}
    effective_enabled = _escape_html(str(status.get("effective_enabled", "unknown")).lower())
    preferences = (
        snapshot.get("preferences") if isinstance(snapshot.get("preferences"), list) else []
    )
    history = (
        snapshot.get("command_history") if isinstance(snapshot.get("command_history"), list) else []
    )
    summaries = (
        snapshot.get("conversation_summaries")
        if isinstance(snapshot.get("conversation_summaries"), list)
        else []
    )
    return f"""<section>
      <h2>Snapshot</h2>
      <dl>
        <dt>Effective enabled</dt><dd>{effective_enabled}</dd>
        <dt>Preferences</dt><dd>{len(preferences)}</dd>
        <dt>Command history</dt><dd>{len(history)}</dd>
        <dt>Summaries</dt><dd>{len(summaries)}</dd>
      </dl>
      {_render_memory_preferences(preferences)}
      {_render_memory_command_history(history)}
      {_render_memory_summaries(summaries)}
    </section>"""


def _render_memory_preferences(items: list[Any]) -> str:
    if not items:
        return _render_memory_empty("Preferences", "No preferences saved.")
    rows = "\n".join(
        "<tr>"
        f"<td>{_escape_html(str(_dict_value(item, 'key')))}</td>"
        f'<td class="preview">{_render_preview_value(_dict_value(item, "value_preview"))}</td>'
        f"<td>{_escape_html(str(_dict_value(item, 'source')))}</td>"
        f"<td>{_escape_html(str(_dict_value(item, 'updated_at')))}</td>"
        "</tr>"
        for item in items[:10]
    )
    return _render_memory_table(
        "Preferences",
        ("Key", "Preview", "Source", "Updated"),
        rows,
        total_count=len(items),
    )


def _render_memory_command_history(items: list[Any]) -> str:
    if not items:
        return _render_memory_empty("Command History", "No command history saved.")
    rows = "\n".join(
        "<tr>"
        f"<td>{_escape_html(str(_dict_value(item, 'id')))}</td>"
        f'<td class="preview">{_render_preview_value(_dict_value(item, "command_preview"))}</td>'
        f"<td>{_escape_html(str(_dict_value(item, 'source')))}</td>"
        f"<td>{_escape_html(str(_dict_value(item, 'created_at')))}</td>"
        "</tr>"
        for item in items[:10]
    )
    return _render_memory_table(
        "Command History",
        ("ID", "Preview", "Source", "Created"),
        rows,
        total_count=len(items),
    )


def _render_memory_summaries(items: list[Any]) -> str:
    if not items:
        return _render_memory_empty("Conversation Summaries", "No conversation summaries saved.")
    rows = "\n".join(
        "<tr>"
        f"<td>{_escape_html(str(_dict_value(item, 'id')))}</td>"
        f'<td class="preview">{_render_preview_value(_dict_value(item, "summary_preview"))}</td>'
        f"<td>{_escape_html(str(_dict_value(item, 'message_count')))}</td>"
        f"<td>{_escape_html(str(_dict_value(item, 'created_at')))}</td>"
        "</tr>"
        for item in items[:10]
    )
    return _render_memory_table(
        "Conversation Summaries",
        ("ID", "Preview", "Messages", "Created"),
        rows,
        total_count=len(items),
    )


def _render_memory_empty(title: str, message: str) -> str:
    return f"""<section>
      <h3>{_escape_html(title)}</h3>
      <p class="empty">{_escape_html(message)}</p>
    </section>"""


def _render_memory_table(
    title: str,
    headers: tuple[str, ...],
    rows: str,
    *,
    total_count: int,
) -> str:
    header_html = "".join(f'<th scope="col">{_escape_html(header)}</th>' for header in headers)
    extra = total_count - 10
    extra_line = f'<p class="meta">{extra} more not shown.</p>' if extra > 0 else ""
    return f"""<section>
      <h3>{_escape_html(title)}</h3>
      <table aria-label="{_escape_html(title)}">
        <thead><tr>{header_html}</tr></thead>
        <tbody>{rows}</tbody>
      </table>
      {extra_line}
    </section>"""


def _render_preview_value(value: Any) -> str:
    if isinstance(value, dict):
        preview = _escape_html(str(value.get("preview", "")))
        length = _escape_html(str(value.get("length", "unknown")))
        truncated = str(bool(value.get("truncated"))).lower()
        return f'{preview}<br><span class="meta">length {length}, truncated {truncated}</span>'
    return _escape_html(json.dumps(_json_safe(value), sort_keys=True))


def _dict_value(value: Any, key: str) -> Any:
    return value.get(key, "") if isinstance(value, dict) else ""


def _memory_result_status(*, success: bool, pending_id: object | None) -> str:
    if pending_id:
        return "confirmation pending"
    if success:
        return "success"
    return "failed"


def _render_memory_result_banner(status_text: str, pending_id: object | None) -> str:
    if pending_id:
        return (
            '<p class="banner pending">Confirmation pending before this memory action '
            f"can change the store: {_escape_html(str(pending_id))}</p>"
        )
    if status_text == "success":
        return '<p class="banner success">Memory privacy action completed.</p>'
    return '<p class="banner failed">Memory privacy action did not complete.</p>'


def _render_confirmation_html(
    confirmation: ConfirmationViewModel,
    *,
    pending_confirmations: tuple[ConfirmationViewModel, ...] = (),
    result_message: str | None = None,
) -> str:
    args_preview = _escape_html(
        json.dumps(_json_safe(confirmation.arguments_preview), indent=2, sort_keys=True)
    )
    action_id = _escape_html(confirmation.action_id)
    action_id_json = json.dumps(confirmation.action_id)
    pending_items = _render_pending_confirmation_items(
        pending_confirmations or (confirmation,),
        active_action_id=confirmation.action_id,
    )
    result_banner = (
        f'<p class="result-banner">{_escape_html(result_message)}</p>' if result_message else ""
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Atlas Confirmation</title>
  <style>
    body {{ margin: 0; font-family: Segoe UI, Arial, sans-serif; color: #202124; }}
    main {{ padding: 20px; }}
    dl {{ display: grid; grid-template-columns: 150px 1fr; gap: 8px 12px; }}
    dt {{ font-weight: 600; }}
    .result-banner {{
      border: 1px solid #bbf7d0;
      background: #ecfdf5;
      border-radius: 6px;
      padding: 10px 12px;
    }}
    .pending-list {{ margin: 16px 0; }}
    .pending-actions {{ margin: 8px 0 0; padding-left: 20px; }}
    .pending-actions li {{ margin: 6px 0; }}
    .pending-actions li.active {{ font-weight: 600; }}
    .pending-meta {{ color: #6b7280; font-size: 13px; }}
    pre {{ white-space: pre-wrap; overflow-wrap: anywhere; background: #f8fafc; padding: 12px; }}
    .actions {{ display: flex; gap: 8px; margin-top: 16px; }}
    button {{
      border: 1px solid #b8c1cc;
      background: #f8fafc;
      padding: 7px 10px;
      border-radius: 6px;
    }}
    button.approve {{ background: #111827; color: white; }}
  </style>
</head>
<body>
  <main>
    {result_banner}
    <h1>{_escape_html(confirmation.title)}</h1>
    <section class="pending-list" aria-label="Pending confirmations">
      <h2>Pending actions</h2>
      {pending_items}
    </section>
    <dl>
      <dt>Action ID</dt><dd>{action_id}</dd>
      <dt>Tool</dt><dd>{_escape_html(confirmation.tool_name)}</dd>
      <dt>Risk</dt><dd>{_escape_html(confirmation.risk_level)}</dd>
      <dt>Description</dt><dd>{_escape_html(confirmation.description)}</dd>
      <dt>Voice status</dt><dd>{_escape_html(confirmation.spoken_prompt)}</dd>
      <dt>Requested</dt><dd>{_escape_html(confirmation.requested_at_utc)}</dd>
      <dt>Expires</dt><dd>{_escape_html(confirmation.expires_at_utc or "none")}</dd>
    </dl>
    <section>
      <h2>Arguments</h2>
      <pre>{args_preview}</pre>
    </section>
    <div class="actions">
      <button type="button" class="approve" id="approve">Approve</button>
      <button type="button" id="cancel">Cancel</button>
      <output id="result" aria-live="polite"></output>
    </div>
  </main>
  <script>
    async function callAtlasApi(method, actionId) {{
      if (!window.pywebview || !window.pywebview.api || !window.pywebview.api[method]) {{
        return {{ success: false, error: "desktop api unavailable" }};
      }}
      return await window.pywebview.api[method](actionId);
    }}
    const result = document.getElementById("result");
    const approve = document.getElementById("approve");
    const cancel = document.getElementById("cancel");
    function setDecisionState(disabled) {{
      approve.disabled = disabled;
      cancel.disabled = disabled;
    }}
    function responseMessage(response, fallback) {{
      if (response && response.message) return response.message;
      if (response && response.error) return response.error;
      return fallback;
    }}
    document.getElementById("approve").addEventListener("click", async () => {{
      setDecisionState(true);
      const response = await callAtlasApi("approve_confirmation", {action_id_json});
      result.value = response && response.success
        ? responseMessage(response, "Approved")
        : responseMessage(response, "Not approved");
    }});
    document.getElementById("cancel").addEventListener("click", async () => {{
      setDecisionState(true);
      const response = await callAtlasApi("cancel_confirmation", {action_id_json});
      result.value = response && response.success
        ? responseMessage(response, "Cancelled")
        : responseMessage(response, "Not cancelled");
    }});
  </script>
</body>
</html>
"""


def _render_confirmation_closed_html(action_id: str, outcome: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Atlas Confirmation</title>
  <style>
    body {{ margin: 0; font-family: Segoe UI, Arial, sans-serif; color: #202124; }}
    main {{ padding: 20px; }}
  </style>
</head>
<body>
  <main>
    <h1>Confirmation {_escape_html(outcome)}</h1>
    <p>{_escape_html(action_id)}</p>
    <p>No pending confirmations remain.</p>
  </main>
</body>
</html>
"""


def _render_pending_confirmation_items(
    confirmations: tuple[ConfirmationViewModel, ...],
    *,
    active_action_id: str,
) -> str:
    if not confirmations:
        return "<p>No pending confirmations.</p>"
    items: list[str] = []
    for confirmation in confirmations:
        active_class = ' class="active"' if confirmation.action_id == active_action_id else ""
        items.append(
            f"<li{active_class}>"
            f"{_escape_html(confirmation.tool_name)} "
            f'<span class="pending-meta">'
            f"{_escape_html(confirmation.action_id)} | "
            f"risk {_escape_html(confirmation.risk_level)} | "
            f"expires {_escape_html(confirmation.expires_at_utc or 'none')}"
            "</span></li>"
        )
    return f'<p>{len(confirmations)} pending</p><ol class="pending-actions">{"".join(items)}</ol>'


def _render_diagnostic_source_rows(result: DiagnosticExportResult) -> str:
    if not result.source_results:
        return '<tr><td colspan="7">No log sources configured.</td></tr>'
    rows: list[str] = []
    for source in result.source_results:
        status = _diagnostic_source_status(source)
        status_class = _diagnostic_source_status_class(source)
        rows.append(
            "<tr>"
            f"<td>{_escape_html(source.source_id)}"
            f'<br><span class="muted">{_escape_html(source.label)}</span></td>'
            f'<td class="status {status_class}">{_escape_html(status)}</td>'
            f"<td>{str(source.included).lower()}</td>"
            f"<td>{str(source.missing).lower()}</td>"
            f"<td>{str(source.truncated).lower()}</td>"
            f"<td>{source.included_bytes}/{source.original_bytes}</td>"
            f'<td class="path">{_escape_html(source.path)}</td>'
            "</tr>"
        )
    return "\n".join(rows)


def _render_diagnostic_source_summary(result: DiagnosticExportResult) -> str:
    included = len(result.included_source_ids)
    missing = len(result.missing_source_ids)
    truncated = len(result.truncated_source_ids)
    available = max(0, result.source_count - missing)
    summary_items = "\n".join(
        (
            _render_summary_item(result.source_count, "configured"),
            _render_summary_item(included, "included"),
            _render_summary_item(missing, "missing"),
            _render_summary_item(truncated, "truncated"),
        )
    )
    return f"""<section aria-label="Diagnostic source summary">
      <h2>Source summary</h2>
      <div class="summary-grid">
        {summary_items}
      </div>
      <dl class="source-groups">
        <dt>Available sources</dt><dd>{available}</dd>
        <dt>Included sources</dt><dd>{_escape_html(_join_ids(result.included_source_ids))}</dd>
        <dt>Missing sources</dt><dd>{_escape_html(_join_ids(result.missing_source_ids))}</dd>
        <dt>Truncated sources</dt><dd>{_escape_html(_join_ids(result.truncated_source_ids))}</dd>
      </dl>
    </section>"""


def _render_summary_item(count: int, label: str) -> str:
    return (
        f'<div class="summary-item"><strong>{count}</strong>'
        f"<span>{_escape_html(label)}</span></div>"
    )


def _diagnostic_source_status(source: DiagnosticSourceResult) -> str:
    if not source.enabled:
        return "disabled"
    if source.missing:
        return "missing"
    if source.included and source.truncated:
        return "included, truncated"
    if source.included:
        return "included"
    if source.truncated:
        return "skipped by limit"
    return "not included"


def _diagnostic_source_status_class(source: DiagnosticSourceResult) -> str:
    if not source.enabled:
        return "disabled"
    if source.missing:
        return "missing"
    if source.truncated:
        return "truncated"
    if source.included:
        return "included"
    return "failed"


def _settings_save_payload(result: object) -> dict[str, Any]:
    if isinstance(result, SettingsSaveResult):
        message = (
            f"Settings saved: {_join_ids(tuple(result.saved_fields))}"
            if result.success and result.saved_fields
            else "Settings saved."
            if result.success
            else "Settings were not saved."
        )
        return {
            "success": result.success,
            "message": message,
            "saved_fields": _json_safe(result.saved_fields),
            "errors": _json_safe(result.errors),
            "view": _json_safe(asdict(result.view)),
        }
    return _tool_result_payload(result)


def _tool_result_payload(result: object) -> dict[str, Any]:
    to_dict = getattr(result, "to_dict", None)
    if callable(to_dict):
        payload = to_dict()
        return _json_safe(payload) if isinstance(payload, dict) else {"success": False}
    if is_dataclass(result) and not isinstance(result, type):
        payload = _json_safe(asdict(result))
        return payload if isinstance(payload, dict) else {"success": False}
    if isinstance(result, dict):
        return _json_safe(result)
    return {"success": False, "error": str(result)}


def _action_result_payload(result: object) -> dict[str, Any]:
    payload = _tool_result_payload(result)
    if "success" in payload:
        payload["success"] = bool(payload["success"])
        return payload
    if "accepted" in payload:
        payload["success"] = bool(payload["accepted"])
        return payload
    payload["success"] = True
    return payload


def _json_safe(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return _json_safe(asdict(value))
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_json_safe(item) for item in value]
    if isinstance(value, str | int | float | bool) or value is None:
        return value
    return str(value)


def _join_ids(values: tuple[str, ...]) -> str:
    return ", ".join(values) if values else "none"


def _escape_html(value: str) -> str:
    return (
        value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )
