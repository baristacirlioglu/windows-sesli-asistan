from __future__ import annotations

import importlib.util
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, is_dataclass
from enum import StrEnum
from typing import Any, Protocol

from atlas.ui.diagnostics import DiagnosticExportResult
from atlas.ui.settings import SettingsSaveResult, SettingsViewModel, render_settings_shell_html
from atlas.ui.status import StatusModel

QuickActionHandler = Callable[[str], object]
SettingsSaveHandler = Callable[[dict[str, Any]], object]
MemoryActionHandler = Callable[[str, dict[str, Any]], object]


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

    def show_settings(self, view: SettingsViewModel) -> None:
        raise NotImplementedError

    def show_diagnostic_export_result(self, result: DiagnosticExportResult) -> None:
        raise NotImplementedError


@dataclass
class HeadlessDesktopShellAdapter:
    running: bool = False
    status_snapshots: list[StatusModel] = field(default_factory=list)
    settings_views: list[SettingsViewModel] = field(default_factory=list)
    diagnostic_results: list[DiagnosticExportResult] = field(default_factory=list)

    @property
    def backend_id(self) -> str:
        return DesktopShellBackend.HEADLESS.value

    def start(self) -> None:
        self.running = True

    def stop(self) -> None:
        self.running = False

    def sync_status(self, status: StatusModel) -> None:
        self.status_snapshots.append(status)

    def show_settings(self, view: SettingsViewModel) -> None:
        self.settings_views.append(view)

    def show_diagnostic_export_result(self, result: DiagnosticExportResult) -> None:
        self.diagnostic_results.append(result)


@dataclass
class OptionalWindowsDesktopShellAdapter:
    decision: DesktopShellDecision = PHASE8_DESKTOP_SHELL_DECISION
    quick_action_handler: QuickActionHandler | None = None
    settings_save_handler: SettingsSaveHandler | None = None
    memory_action_handler: MemoryActionHandler | None = None
    pystray_module: object | None = field(default=None, repr=False)
    webview_module: object | None = field(default=None, repr=False)
    icon_image_factory: Callable[[StatusModel | None], object | None] | None = field(
        default=None,
        repr=False,
    )
    start_webview_threaded: bool = True
    running: bool = False
    status_snapshots: list[StatusModel] = field(default_factory=list)
    settings_window_open: bool = False
    diagnostic_result_window_open: bool = False
    notification_messages: list[str] = field(default_factory=list)
    _icon: object | None = field(default=None, init=False, repr=False)
    _settings_window: object | None = field(default=None, init=False, repr=False)
    _diagnostic_result_window: object | None = field(default=None, init=False, repr=False)
    _settings_api: object | None = field(default=None, init=False, repr=False)
    _latest_status: StatusModel | None = field(default=None, init=False, repr=False)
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
        self.settings_window_open = False
        self.diagnostic_result_window_open = False

    def sync_status(self, status: StatusModel) -> None:
        self._latest_status = status
        self.status_snapshots.append(status)
        if self._icon is None:
            return
        self._icon.title = self._status_title()
        self._icon.menu = self._build_tray_menu()
        update_menu = getattr(self._icon, "update_menu", None)
        if callable(update_menu):
            update_menu()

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

    def bind_quick_action_handler(self, handler: QuickActionHandler) -> None:
        self.quick_action_handler = handler

    def bind_settings_save_handler(self, handler: SettingsSaveHandler) -> None:
        self.settings_save_handler = handler

    def bind_memory_action_handler(self, handler: MemoryActionHandler) -> None:
        self.memory_action_handler = handler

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
        return _tool_result_payload(result)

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
            if window_kind == "settings":
                self.settings_window_open = False
                self._settings_window = None
            else:
                self.diagnostic_result_window_open = False
                self._diagnostic_result_window = None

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

    def _start_webview(self, start: Callable[..., object]) -> None:
        try:
            start(debug=False)
        except TypeError:
            start()

    def _noop(self, *_: object) -> None:
        return None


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
    error = f"<p>Error: {_escape_html(result.error or 'unknown error')}</p>" if result.error else ""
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
      <dt>Included bytes</dt><dd>{result.included_bytes}</dd>
      <dt>Truncated</dt><dd>{str(result.truncated).lower()}</dd>
    </dl>
  </main>
</body>
</html>
"""


def _settings_save_payload(result: object) -> dict[str, Any]:
    if isinstance(result, SettingsSaveResult):
        return {
            "success": result.success,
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
    if isinstance(result, dict):
        return _json_safe(result)
    return {"success": False, "error": str(result)}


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
