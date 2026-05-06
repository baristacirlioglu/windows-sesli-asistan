from __future__ import annotations

import json
import logging
from collections import deque
from collections.abc import Callable, Mapping
from typing import Any, Protocol
from urllib.parse import urlencode

from atlas.app.config import AtlasConfig
from atlas.app.control_plane import normalize_voice_input_mode
from atlas.audio.pipeline import (
    INPUT_AUDIO_BUFFER_CLEAR_EVENT,
    INPUT_AUDIO_BUFFER_COMMIT_EVENT,
)
from atlas.realtime.events import (
    RealtimeEvent,
    RealtimeEventType,
    extract_error_message,
    is_tool_call_event,
    normalize_realtime_event,
)
from atlas.realtime.instructions import REALTIME_SYSTEM_INSTRUCTIONS
from atlas.realtime.session import RealtimeSession, build_session_update_event
from atlas.realtime.tool_bridge import (
    ToolBridge,
    build_response_create_event,
    build_tool_result_event,
    extract_tool_call_payloads,
    normalize_tool_call_event,
)
from atlas.tools.registry import ToolRegistry
from atlas.tools.schemas import ToolResult

logger = logging.getLogger(__name__)

RESPONSE_CANCEL_EVENT = "response.cancel"
CONVERSATION_ITEM_TRUNCATE_EVENT = "conversation.item.truncate"

TOOL_RESULT_RESPONSE_INSTRUCTIONS = """
Arac sonucundan sonra yalnizca sonucu soyle.
Eger sonuc requires_confirmation=true veya pending_confirmation_id tasiyorsa sadece sunu soyle:
"Bu islem icin onay gerekiyor. Atlas penceresindeki onayi bekliyorum."
"Tamam", "harika", "elbette", "olur" gibi dolgu/onay kelimeleriyle baslama.
Uygulama acildiysa sadece "Uygulama acildi." gibi kisa ve anlamli bir cumle kur.
Islem basarisizsa sebebi kisa Turkce bir cumleyle soyle.
""".strip()


class RealtimeTransportError(RuntimeError):
    pass


class RealtimeTransport(Protocol):
    @property
    def is_connected(self) -> bool:
        raise NotImplementedError

    def connect(self) -> None:
        raise NotImplementedError

    def send_event(self, event: dict[str, Any]) -> None:
        raise NotImplementedError

    def receive_event(self) -> dict[str, Any] | None:
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError


class WebSocketRealtimeTransport:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str,
        connect_timeout_seconds: float,
        close_timeout_seconds: float,
        receive_timeout_seconds: float = 0.02,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("?")
        self.connect_timeout_seconds = connect_timeout_seconds
        self.receive_timeout_seconds = receive_timeout_seconds
        self.close_timeout_seconds = close_timeout_seconds
        self._websocket: Any | None = None
        self._connected = False

    @property
    def is_connected(self) -> bool:
        return self._connected

    def connect(self) -> None:
        if self._connected:
            logger.debug("realtime_websocket_connect_ignored_already_connected")
            return

        try:
            import websocket
        except ImportError as exc:
            raise RealtimeTransportError(
                "websocket-client is required for realtime WebSocket transport."
            ) from exc

        url = _build_realtime_url(self.base_url, self.model)
        headers = [f"Authorization: Bearer {self.api_key}"]
        try:
            self._websocket = websocket.create_connection(
                url,
                header=headers,
                timeout=self.connect_timeout_seconds,
            )
        except Exception as exc:
            raise RealtimeTransportError("Realtime WebSocket connection failed.") from exc

        set_timeout = getattr(self._websocket, "settimeout", None)
        if callable(set_timeout):
            set_timeout(max(0.001, self.receive_timeout_seconds))

        self._connected = True
        logger.info("realtime_websocket_connected", extra={"model": self.model})

    def send_event(self, event: dict[str, Any]) -> None:
        if not self._connected or self._websocket is None:
            raise RealtimeTransportError("Realtime WebSocket is not connected.")

        try:
            payload = json.dumps(event)
            self._websocket.send(payload)
        except (TypeError, ValueError) as exc:
            raise RealtimeTransportError("Realtime event is not JSON serializable.") from exc
        except Exception as exc:
            raise RealtimeTransportError("Realtime WebSocket send failed.") from exc

    def receive_event(self) -> dict[str, Any] | None:
        if not self._connected or self._websocket is None:
            return None

        try:
            message = self._websocket.recv()
        except Exception as exc:
            if exc.__class__.__name__ == "WebSocketTimeoutException":
                return None
            raise RealtimeTransportError("Realtime WebSocket receive failed.") from exc

        if not message:
            return None
        if isinstance(message, bytes):
            message = message.decode("utf-8")

        try:
            event = json.loads(message)
        except json.JSONDecodeError as exc:
            raise RealtimeTransportError("Realtime WebSocket returned invalid JSON.") from exc

        if not isinstance(event, dict):
            raise RealtimeTransportError("Realtime WebSocket event must be a JSON object.")
        return event

    def close(self) -> None:
        if not self._connected and self._websocket is None:
            return

        websocket = self._websocket
        self._websocket = None
        self._connected = False
        if websocket is None:
            return

        try:
            websocket.close(timeout=self.close_timeout_seconds)
        except TypeError:
            websocket.close()
        except Exception:
            logger.exception("realtime_websocket_close_failed")


class FakeRealtimeTransport:
    def __init__(self, incoming_events: list[dict[str, Any]] | None = None) -> None:
        self.incoming_events: deque[dict[str, Any]] = deque(incoming_events or [])
        self.sent_events: list[dict[str, Any]] = []
        self._connected = False

    @property
    def is_connected(self) -> bool:
        return self._connected

    def connect(self) -> None:
        self._connected = True

    def send_event(self, event: dict[str, Any]) -> None:
        if not self._connected:
            raise RealtimeTransportError("Fake realtime transport is not connected.")
        self.sent_events.append(event)

    def receive_event(self) -> dict[str, Any] | None:
        if not self._connected or not self.incoming_events:
            return None
        return self.incoming_events.popleft()

    def close(self) -> None:
        self._connected = False

    def queue_event(self, event: dict[str, Any]) -> None:
        self.incoming_events.append(event)


class RealtimeClient:
    def __init__(
        self,
        config: AtlasConfig,
        *,
        registry: ToolRegistry | None = None,
        tool_bridge: ToolBridge | None = None,
        transport: RealtimeTransport | None = None,
        instructions_provider: Callable[[], str] | None = None,
    ) -> None:
        self.config = config
        self.registry = registry or ToolRegistry()
        self.tool_bridge = tool_bridge
        self.transport = transport
        self.instructions_provider = instructions_provider or (lambda: REALTIME_SYSTEM_INSTRUCTIONS)
        self.session: RealtimeSession | None = None
        self.sent_events: list[dict[str, Any]] = []
        self._pending_tool_calls: dict[str, dict[str, Any]] = {}
        self._handled_tool_call_ids: set[str] = set()

    @property
    def connected(self) -> bool:
        return bool(self.transport and self.transport.is_connected)

    def connect(self, *, force_real_transport: bool = False) -> RealtimeSession:
        if self.session and self.transport and self.transport.is_connected:
            logger.debug("realtime_connect_ignored_already_connected")
            return self.session

        self.session = RealtimeSession(model=self.config.model)
        self.session.mark_connecting()
        self.transport = self.transport or self._create_transport(force_real_transport)
        self._pending_tool_calls.clear()
        self._handled_tool_call_ids.clear()

        try:
            self.transport.connect()
            self.session.mark_connected()
            logger.info(
                "realtime_session_connected",
                extra={"session_id": self.session.session_id, "model": self.config.model},
            )
            self.update_session()
        except RealtimeTransportError as exc:
            self.session.mark_error(str(exc))
            logger.error("realtime_connect_failed", extra={"error": str(exc)})
        return self.session

    def update_session(self) -> None:
        self._require_connected_transport()
        tools = self.registry.realtime_schemas()
        event = build_session_update_event(
            model=self.config.model,
            instructions=self.instructions_provider(),
            tools=tools,
            output_modalities=["audio"],
            audio_sample_rate=self.config.audio_sample_rate,
            turn_detection=_turn_detection_for_config(self.config),
            vad_threshold=self.config.realtime_vad_threshold,
            vad_prefix_padding_ms=self.config.realtime_vad_prefix_padding_ms,
            vad_silence_duration_ms=self.config.realtime_vad_silence_duration_ms,
            semantic_vad_eagerness=self.config.realtime_semantic_vad_eagerness,
            input_transcription=_build_input_transcription(self.config),
        )
        self._send_event(event)
        if self.session:
            self.session.mark_configured()
        logger.info("realtime_session_update_sent", extra={"tool_count": len(tools)})

    def send_user_text(self, text: str) -> None:
        self._require_connected_transport()
        item_event = {
            "type": "conversation.item.create",
            "item": {
                "type": "message",
                "role": "user",
                "content": [{"type": "input_text", "text": text}],
            },
        }
        self._send_event(item_event)
        self._send_event(build_response_create_event())
        logger.info("realtime_user_text_sent", extra={"text_length": len(text)})

    def clear_input_audio_buffer(self) -> None:
        self._send_event({"type": INPUT_AUDIO_BUFFER_CLEAR_EVENT})
        logger.info("realtime_input_audio_buffer_clear_sent")

    def commit_input_audio_buffer(self) -> None:
        self._send_event({"type": INPUT_AUDIO_BUFFER_COMMIT_EVENT})
        logger.info("realtime_input_audio_buffer_commit_sent")

    def request_response(self) -> None:
        self._send_event(build_response_create_event())
        logger.info("realtime_response_create_sent")

    def commit_audio_turn(self) -> None:
        self.commit_input_audio_buffer()
        self.request_response()

    def cancel_response(self) -> None:
        self._send_event({"type": RESPONSE_CANCEL_EVENT})
        logger.info("realtime_response_cancel_sent")

    def truncate_conversation_item(
        self,
        *,
        item_id: str,
        content_index: int = 0,
        audio_end_ms: int,
    ) -> None:
        self._send_event(
            {
                "type": CONVERSATION_ITEM_TRUNCATE_EVENT,
                "item_id": item_id,
                "content_index": max(0, int(content_index)),
                "audio_end_ms": max(0, int(audio_end_ms)),
            }
        )
        logger.info(
            "realtime_conversation_item_truncate_sent",
            extra={"item_id": item_id, "audio_end_ms": audio_end_ms},
        )

    def send_event(self, event: dict[str, Any]) -> None:
        self._send_event(event)

    def handle_next_event(self) -> RealtimeEvent | None:
        self._require_connected_transport()
        raw_event = self.transport.receive_event()
        if raw_event is None:
            return None
        return self.handle_event(raw_event)

    def handle_event(self, event: RealtimeEvent | Mapping[str, Any]) -> RealtimeEvent:
        realtime_event = (
            event if isinstance(event, RealtimeEvent) else normalize_realtime_event(event)
        )

        if self.session:
            self.session.mark_event_received()

        if realtime_event.type == RealtimeEventType.SESSION_CREATED:
            self._handle_session_created(realtime_event)
        elif realtime_event.type == RealtimeEventType.SESSION_UPDATED and self.session:
            self.session.mark_configured()
        elif realtime_event.type == RealtimeEventType.ERROR and self.session:
            self.session.mark_error(extract_error_message(realtime_event.raw_event))
            logger.error("realtime_error_event_received", extra={"error": self.session.last_error})
        elif is_tool_call_event(realtime_event.raw_event):
            self._handle_tool_call_event(realtime_event)
        else:
            logger.debug("realtime_event_received", extra={"event_type": realtime_event.type})

        return realtime_event

    def disconnect(self) -> None:
        if self.session:
            self.session.mark_closing()

        if self.transport:
            self.transport.close()

        if self.session:
            self.session.mark_closed()
            logger.info(
                "realtime_session_disconnected",
                extra={"session_id": self.session.session_id},
            )

    def close_session(self) -> None:
        self.disconnect()

    def _create_transport(self, force_real_transport: bool) -> RealtimeTransport:
        should_use_real_transport = force_real_transport or (
            self.config.realtime_enabled and not self.config.realtime_mock_mode
        )

        if not should_use_real_transport or not self.config.openai_api_key:
            if should_use_real_transport and not self.config.openai_api_key:
                logger.warning("realtime_real_transport_skipped_missing_api_key")
            return FakeRealtimeTransport()

        return WebSocketRealtimeTransport(
            api_key=self.config.openai_api_key,
            model=self.config.model,
            base_url=self.config.realtime_url,
            connect_timeout_seconds=self.config.realtime_connect_timeout_seconds,
            receive_timeout_seconds=self.config.realtime_receive_timeout_seconds,
            close_timeout_seconds=self.config.realtime_close_timeout_seconds,
        )

    def _handle_session_created(self, event: RealtimeEvent) -> None:
        if not self.session:
            return
        session_payload = event.raw_event.get("session")
        if isinstance(session_payload, dict):
            self.session.apply_server_session(session_payload)
        self.session.mark_connected()

    def _handle_tool_call_event(self, event: RealtimeEvent) -> None:
        if not self.tool_bridge:
            logger.warning("realtime_tool_call_ignored_no_tool_bridge")
            return

        payloads = extract_tool_call_payloads(event.raw_event)
        if not payloads:
            logger.warning("realtime_tool_call_ignored_missing_payload")
            return

        response_id = _extract_response_id(event.raw_event)
        pending_keys: list[str] = []
        for payload in payloads:
            key = _tool_call_key(payload)
            if key in self._handled_tool_call_ids:
                logger.info("realtime_tool_call_duplicate_ignored", extra={"call_id": key})
                continue
            self._pending_tool_calls[key] = dict(payload)
            pending_keys.append(key)

        if event.type != RealtimeEventType.RESPONSE_DONE:
            logger.debug(
                "realtime_tool_call_deferred_until_response_done",
                extra={"response_id": response_id, "pending_count": len(pending_keys)},
            )
            return

        result_sent = False
        for key in pending_keys:
            payload = self._pending_tool_calls.get(key)
            if payload is None or key in self._handled_tool_call_ids:
                continue
            if self._execute_tool_call_payload(payload):
                result_sent = True
            self._handled_tool_call_ids.add(key)
            self._pending_tool_calls.pop(key, None)

        if result_sent:
            self._require_connected_transport()
            self._send_event(
                build_response_create_event(instructions=TOOL_RESULT_RESPONSE_INSTRUCTIONS)
            )

    def _execute_tool_call_payload(self, payload: Mapping[str, Any]) -> bool:
        try:
            request = normalize_tool_call_event(payload)
        except (ValueError, json.JSONDecodeError) as exc:
            logger.warning("realtime_tool_call_invalid", extra={"error": str(exc)})
            self.tool_bridge.audit_logger.record(
                "tool_call.invalid",
                severity="WARNING",
                outcome="error",
                data={"event": dict(payload)},
                error=str(exc),
            )
            request = None
            fallback_call_id = _extract_call_id(payload)
            result = ToolResult(success=False, message="Invalid tool call.", error=str(exc))
        else:
            fallback_call_id = request.call_id
            result = self.tool_bridge.handle_tool_call(payload)

        self._require_connected_transport()
        self._send_event(build_tool_result_event(fallback_call_id, result))
        logger.info(
            "realtime_tool_call_result_sent",
            extra={"tool_name": request.name if request else None, "success": result.success},
        )
        return True

    def _send_event(self, event: dict[str, Any]) -> None:
        self._require_connected_transport()
        self.transport.send_event(event)
        self.sent_events.append(event)

    def _require_connected_transport(self) -> None:
        if not self.transport or not self.transport.is_connected:
            raise RuntimeError("Realtime transport is not connected.")


def _build_realtime_url(base_url: str, model: str) -> str:
    separator = "&" if "?" in base_url else "?"
    return f"{base_url}{separator}{urlencode({'model': model})}"


def _build_input_transcription(config: AtlasConfig) -> dict[str, Any] | None:
    if not config.realtime_input_transcription_enabled:
        return None

    transcription: dict[str, Any] = {
        "model": config.realtime_input_transcription_model,
        "language": config.realtime_input_transcription_language,
    }
    prompt = config.realtime_input_transcription_prompt
    if prompt:
        transcription["prompt"] = prompt
    return transcription


def _turn_detection_for_config(config: AtlasConfig) -> str:
    if normalize_voice_input_mode(config.voice_input_mode) in {
        "push_to_talk_hold",
        "push_to_talk_toggle",
    }:
        return "manual"
    return config.realtime_turn_detection


def _tool_call_key(payload: Mapping[str, Any]) -> str:
    call_id = _extract_call_id(payload)
    if call_id:
        return call_id

    name = payload.get("name")
    arguments = payload.get("arguments")
    return f"missing:{name}:{arguments}"


def _extract_response_id(raw_event: Mapping[str, Any]) -> str | None:
    response_id = raw_event.get("response_id")
    if isinstance(response_id, str) and response_id.strip():
        return response_id

    response = raw_event.get("response")
    if isinstance(response, Mapping):
        response_id = response.get("id")
        if isinstance(response_id, str) and response_id.strip():
            return response_id

    return None


def _extract_call_id(raw_event: Mapping[str, Any]) -> str | None:
    call_id = raw_event.get("call_id") or raw_event.get("id")
    if isinstance(call_id, str) and call_id.strip():
        return call_id

    item = raw_event.get("item")
    if isinstance(item, Mapping):
        item_call_id = item.get("call_id") or item.get("id")
        if isinstance(item_call_id, str) and item_call_id.strip():
            return item_call_id
    return None
