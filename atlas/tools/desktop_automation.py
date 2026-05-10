from __future__ import annotations

import os
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar, Protocol

from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult

KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010

KEY_CODES: dict[str, int] = {
    "alt": 0x12,
    "backspace": 0x08,
    "ctrl": 0x11,
    "delete": 0x2E,
    "down": 0x28,
    "end": 0x23,
    "enter": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "f4": 0x73,
    "home": 0x24,
    "left": 0x25,
    "media_next": 0xB0,
    "media_play_pause": 0xB3,
    "media_previous": 0xB1,
    "pagedown": 0x22,
    "pageup": 0x21,
    "right": 0x27,
    "shift": 0x10,
    "space": 0x20,
    "tab": 0x09,
    "up": 0x26,
    "win": 0x5B,
}
for character in "abcdefghijklmnopqrstuvwxyz0123456789":
    KEY_CODES[character] = ord(character.upper())


class DesktopAutomationAdapter(Protocol):
    def click(self, x: int, y: int, *, button: str = "left", clicks: int = 1) -> None:
        raise NotImplementedError

    def type_text(self, text: str) -> None:
        raise NotImplementedError

    def press_key(self, key: str) -> None:
        raise NotImplementedError

    def hotkey(self, keys: Sequence[str]) -> None:
        raise NotImplementedError


class WindowsDesktopAutomationAdapter:
    def click(self, x: int, y: int, *, button: str = "left", clicks: int = 1) -> None:
        if os.name != "nt":
            raise OSError("Desktop automation is only available on Windows.")
        import ctypes

        ctypes.windll.user32.SetCursorPos(int(x), int(y))
        down, up = (
            (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP)
            if button == "right"
            else (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP)
        )
        for _ in range(max(1, clicks)):
            ctypes.windll.user32.mouse_event(down, 0, 0, 0, 0)
            ctypes.windll.user32.mouse_event(up, 0, 0, 0, 0)
            time.sleep(0.04)

    def type_text(self, text: str) -> None:
        if os.name != "nt":
            raise OSError("Desktop text input is only available on Windows.")
        import ctypes

        for character in text:
            code = ord(character)
            ctypes.windll.user32.keybd_event(0, code, KEYEVENTF_UNICODE, 0)
            ctypes.windll.user32.keybd_event(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0)

    def press_key(self, key: str) -> None:
        vk_code = _key_code(key)
        _send_key(vk_code)

    def hotkey(self, keys: Sequence[str]) -> None:
        if not keys:
            raise ValueError("Hotkey requires at least one key.")
        codes = [_key_code(key) for key in keys]
        for code in codes:
            _key_down(code)
        for code in reversed(codes):
            _key_up(code)


@dataclass
class RecordingDesktopAutomationAdapter:
    actions: list[tuple[str, Any]] = field(default_factory=list)

    def click(self, x: int, y: int, *, button: str = "left", clicks: int = 1) -> None:
        self.actions.append(("click", {"x": x, "y": y, "button": button, "clicks": clicks}))

    def type_text(self, text: str) -> None:
        self.actions.append(("type_text", text))

    def press_key(self, key: str) -> None:
        self.actions.append(("press_key", key))

    def hotkey(self, keys: Sequence[str]) -> None:
        self.actions.append(("hotkey", tuple(keys)))


class DesktopAutomationTool(BaseTool):
    name: ClassVar[str] = "desktop.automation"
    description: ClassVar[str] = (
        "High-risk confirmed desktop automation for the active window: click, type, "
        "press keys, hotkeys, close active tab/window, and media keys. Prefer typed "
        "semantic tools first; use this only when the user asks for direct UI control."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.HIGH
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": [
                    "click",
                    "double_click",
                    "right_click",
                    "type_text",
                    "press_key",
                    "hotkey",
                    "close_active_tab",
                    "close_active_window",
                    "media_play_pause",
                    "media_next",
                    "media_previous",
                ],
            },
            "x": {"type": "integer", "description": "Screen x coordinate for click."},
            "y": {"type": "integer", "description": "Screen y coordinate for click."},
            "text": {
                "type": "string",
                "description": "Text payload for type_text. Limited to 500 characters.",
            },
            "key": {"type": "string", "description": "Single key for press_key."},
            "keys": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Keys for a hotkey, e.g. ['ctrl', 'w'].",
            },
            "app_hint": {
                "type": "string",
                "description": "Optional active app hint for audit/UI context.",
            },
        },
        "required": ["action"],
        "additionalProperties": False,
    }

    def __init__(self, adapter: DesktopAutomationAdapter | None = None) -> None:
        self._adapter = adapter or WindowsDesktopAutomationAdapter()

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        action = str(args.get("action", "")).strip().casefold()
        app_hint = str(args.get("app_hint", "")).strip() or None
        try:
            if action in {"click", "double_click", "right_click"}:
                x, y = _coordinates(args)
                button = "right" if action == "right_click" else "left"
                clicks = 2 if action == "double_click" else 1
                self._adapter.click(x, y, button=button, clicks=clicks)
                return _automation_success(action, app_hint=app_hint, x=x, y=y, button=button)
            if action == "type_text":
                text = _text_payload(args)
                self._adapter.type_text(text)
                return _automation_success(action, app_hint=app_hint, text_length=len(text))
            if action == "press_key":
                key = _single_key(args)
                self._adapter.press_key(key)
                return _automation_success(action, app_hint=app_hint, key=key)
            if action == "hotkey":
                keys = _hotkey_payload(args)
                self._adapter.hotkey(keys)
                return _automation_success(action, app_hint=app_hint, keys=keys)
            if action == "close_active_tab":
                self._adapter.hotkey(("ctrl", "w"))
                return _automation_success(action, app_hint=app_hint, keys=("ctrl", "w"))
            if action == "close_active_window":
                self._adapter.hotkey(("alt", "f4"))
                return _automation_success(action, app_hint=app_hint, keys=("alt", "f4"))
            if action in {"media_play_pause", "media_next", "media_previous"}:
                media_key = action.removeprefix("media_")
                self._adapter.press_key(f"media_{media_key}")
                return _automation_success(action, app_hint=app_hint, key=f"media_{media_key}")
        except (OSError, ValueError) as exc:
            return ToolResult(
                success=False,
                message="Masaustu otomasyon islemi tamamlanamadi.",
                error=str(exc),
                data={
                    "tool_name": self.name,
                    "action": action,
                    "app_hint": app_hint,
                    "executed": False,
                    "policy": "confirmed_active_window_desktop_automation",
                },
            )

        return ToolResult(
            success=False,
            message="Desteklenmeyen masaustu otomasyon islemi.",
            error=f"Unsupported desktop automation action: {action}",
            data={
                "tool_name": self.name,
                "action": action,
                "app_hint": app_hint,
                "allowed_actions": self.input_schema["properties"]["action"]["enum"],
            },
        )


class AppDesktopActionTool(BaseTool):
    name: ClassVar[str] = "app.desktop_action"
    description: ClassVar[str] = (
        "High-risk confirmed semantic actions for common active desktop apps such as "
        "Chrome, WhatsApp and Spotify. It translates app-specific requests into "
        "auditable hotkeys/text input instead of arbitrary scripts."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.HIGH
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "app": {
                "type": "string",
                "enum": ["chrome", "whatsapp", "spotify", "active_window"],
            },
            "action": {
                "type": "string",
                "enum": [
                    "close_tab",
                    "new_tab",
                    "focus_address_bar",
                    "reload",
                    "back",
                    "forward",
                    "search_or_open",
                    "search_chat",
                    "new_chat",
                    "play_pause",
                    "next_track",
                    "previous_track",
                    "close_window",
                ],
            },
            "text": {
                "type": "string",
                "description": "Search, URL, chat/contact or command text when required.",
            },
        },
        "required": ["app", "action"],
        "additionalProperties": False,
    }

    def __init__(self, adapter: DesktopAutomationAdapter | None = None) -> None:
        self._adapter = adapter or WindowsDesktopAutomationAdapter()

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        app = str(args.get("app", "")).strip().casefold()
        action = str(args.get("action", "")).strip().casefold()
        text = str(args.get("text", "")).strip()
        try:
            sequence = _semantic_sequence(app, action, text)
            for step in sequence:
                _run_semantic_step(self._adapter, step)
        except (OSError, ValueError) as exc:
            return ToolResult(
                success=False,
                message="Uygulama ici islem tamamlanamadi.",
                error=str(exc),
                data={
                    "tool_name": self.name,
                    "app": app,
                    "action": action,
                    "executed": False,
                    "policy": "confirmed_common_app_semantic_desktop_actions",
                },
            )

        return ToolResult(
            success=True,
            message=f"{app} icin {action} islemi uygulandi.",
            data={
                "tool_name": self.name,
                "app": app,
                "action": action,
                "step_count": len(sequence),
                "executed": True,
                "policy": "confirmed_common_app_semantic_desktop_actions",
            },
        )


def _automation_success(action: str, *, app_hint: str | None, **data: Any) -> ToolResult:
    return ToolResult(
        success=True,
        message="Masaustu otomasyon islemi uygulandi.",
        data={
            "tool_name": DesktopAutomationTool.name,
            "action": action,
            "app_hint": app_hint,
            "executed": True,
            "policy": "confirmed_active_window_desktop_automation",
            **data,
        },
    )


def _coordinates(args: Mapping[str, Any]) -> tuple[int, int]:
    try:
        x = int(args.get("x"))
        y = int(args.get("y"))
    except (TypeError, ValueError) as exc:
        raise ValueError("Click actions require integer x and y coordinates.") from exc
    if x < 0 or y < 0:
        raise ValueError("Click coordinates must be non-negative.")
    return x, y


def _text_payload(args: Mapping[str, Any]) -> str:
    text = str(args.get("text", ""))
    if not text:
        raise ValueError("Text input requires text.")
    if len(text) > 500:
        raise ValueError("Text input is limited to 500 characters.")
    return text


def _single_key(args: Mapping[str, Any]) -> str:
    key = str(args.get("key", "")).strip().casefold()
    if key not in KEY_CODES:
        raise ValueError(f"Unsupported key: {key}")
    return key


def _hotkey_payload(args: Mapping[str, Any]) -> tuple[str, ...]:
    raw_keys = args.get("keys")
    if not isinstance(raw_keys, list | tuple):
        raise ValueError("Hotkey requires a keys array.")
    keys = tuple(str(key).strip().casefold() for key in raw_keys if str(key).strip())
    if not keys:
        raise ValueError("Hotkey requires at least one key.")
    unsupported = [key for key in keys if key not in KEY_CODES]
    if unsupported:
        raise ValueError(f"Unsupported hotkey keys: {', '.join(unsupported)}")
    return keys


def _key_code(key: str) -> int:
    normalized = key.strip().casefold()
    try:
        return KEY_CODES[normalized]
    except KeyError as exc:
        raise ValueError(f"Unsupported key: {key}") from exc


def _send_key(vk_code: int) -> None:
    _key_down(vk_code)
    _key_up(vk_code)


def _key_down(vk_code: int) -> None:
    if os.name != "nt":
        raise OSError("Desktop key input is only available on Windows.")
    import ctypes

    ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)


def _key_up(vk_code: int) -> None:
    if os.name != "nt":
        raise OSError("Desktop key input is only available on Windows.")
    import ctypes

    ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)


SemanticStep = tuple[str, Any]


def _semantic_sequence(app: str, action: str, text: str) -> tuple[SemanticStep, ...]:
    if action == "close_window":
        return (("hotkey", ("alt", "f4")),)
    if app == "chrome":
        return _chrome_sequence(action, text)
    if app == "whatsapp":
        return _whatsapp_sequence(action, text)
    if app == "spotify":
        return _spotify_sequence(action)
    if app == "active_window" and action == "close_tab":
        return (("hotkey", ("ctrl", "w")),)
    raise ValueError(f"Unsupported app/action pair: {app}/{action}")


def _chrome_sequence(action: str, text: str) -> tuple[SemanticStep, ...]:
    mapping: dict[str, tuple[SemanticStep, ...]] = {
        "close_tab": (("hotkey", ("ctrl", "w")),),
        "new_tab": (("hotkey", ("ctrl", "t")),),
        "focus_address_bar": (("hotkey", ("ctrl", "l")),),
        "reload": (("hotkey", ("ctrl", "r")),),
        "back": (("hotkey", ("alt", "left")),),
        "forward": (("hotkey", ("alt", "right")),),
    }
    if action == "search_or_open":
        if not text:
            raise ValueError("Chrome search_or_open requires text.")
        return (("hotkey", ("ctrl", "l")), ("type_text", text), ("press_key", "enter"))
    if action in mapping:
        return mapping[action]
    raise ValueError(f"Unsupported Chrome action: {action}")


def _whatsapp_sequence(action: str, text: str) -> tuple[SemanticStep, ...]:
    if action == "search_chat":
        if not text:
            raise ValueError("WhatsApp search_chat requires text.")
        return (("hotkey", ("ctrl", "f")), ("type_text", text))
    if action == "new_chat":
        return (("hotkey", ("ctrl", "n")),)
    raise ValueError(f"Unsupported WhatsApp action: {action}")


def _spotify_sequence(action: str) -> tuple[SemanticStep, ...]:
    mapping: dict[str, tuple[SemanticStep, ...]] = {
        "play_pause": (("press_key", "media_play_pause"),),
        "next_track": (("press_key", "media_next"),),
        "previous_track": (("press_key", "media_previous"),),
    }
    if action in mapping:
        return mapping[action]
    raise ValueError(f"Unsupported Spotify action: {action}")


def _run_semantic_step(adapter: DesktopAutomationAdapter, step: SemanticStep) -> None:
    action, payload = step
    if action == "hotkey":
        adapter.hotkey(payload)
    elif action == "type_text":
        adapter.type_text(str(payload))
    elif action == "press_key":
        adapter.press_key(str(payload))
    else:
        raise ValueError(f"Unsupported semantic step: {action}")
