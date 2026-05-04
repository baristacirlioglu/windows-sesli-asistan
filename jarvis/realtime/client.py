from __future__ import annotations

import logging
from typing import Any

from jarvis.app.config import JarvisConfig
from jarvis.realtime.events import RealtimeEvent
from jarvis.realtime.session import RealtimeSession

logger = logging.getLogger(__name__)


class RealtimeClient:
    def __init__(self, config: JarvisConfig) -> None:
        self.config = config
        self.session: RealtimeSession | None = None
        self.connected = False

    def connect(self) -> RealtimeSession:
        # TODO: Add OpenAI Realtime WebSocket connection in a later branch.
        self.session = RealtimeSession(model=self.config.model)
        self.connected = True
        logger.info("realtime_session_connected", extra={"session_id": self.session.session_id})
        return self.session

    def disconnect(self) -> None:
        if self.session:
            self.session.mark_closed()
            logger.info(
                "realtime_session_disconnected", extra={"session_id": self.session.session_id}
            )
        self.connected = False
        self.session = None

    def send_user_text(self, text: str) -> None:
        if not self.connected:
            raise RuntimeError("Realtime session is not connected.")
        logger.info("realtime_user_text_queued", extra={"text_length": len(text)})

    def handle_event(self, event: RealtimeEvent | dict[str, Any]) -> None:
        # TODO: Normalize server events and route audio/text/tool calls.
        logger.debug("realtime_event_received", extra={"event": event})

    def close_session(self) -> None:
        self.disconnect()
