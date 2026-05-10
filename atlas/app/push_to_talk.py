from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from atlas.app.config import AtlasConfig
from atlas.app.control_plane import normalize_voice_input_mode
from atlas.realtime.events import RealtimeEvent, RealtimeEventType

if TYPE_CHECKING:
    from atlas.app.orchestration import AtlasConversationOrchestrator

logger = logging.getLogger(__name__)

PUSH_TO_TALK_MODES = {"push_to_talk_hold", "push_to_talk_toggle"}


class PushToTalkState(StrEnum):
    IDLE = "idle"
    LISTENING = "listening"
    AWAITING_RESPONSE = "awaiting_response"
    ERROR = "error"


@dataclass(frozen=True)
class PushToTalkActionResult:
    accepted: bool
    state: PushToTalkState
    reason: str | None = None
    mode: str | None = None


class PushToTalkController:
    def __init__(
        self,
        *,
        config: AtlasConfig,
        orchestrator: AtlasConversationOrchestrator,
        state_listener: Callable[[PushToTalkState], None] | None = None,
    ) -> None:
        self.config = config
        self.orchestrator = orchestrator
        self._state = PushToTalkState.IDLE
        self._state_listener = state_listener
        self.orchestrator.add_push_to_talk_response_listener(self.handle_realtime_event)

    @property
    def mode(self) -> str:
        return normalize_voice_input_mode(self.config.voice_input_mode)

    @property
    def state(self) -> PushToTalkState:
        return self._state

    @property
    def enabled(self) -> bool:
        return self.mode in PUSH_TO_TALK_MODES

    @property
    def is_active(self) -> bool:
        return self._state in {
            PushToTalkState.LISTENING,
            PushToTalkState.AWAITING_RESPONSE,
        }

    def set_state_listener(
        self,
        listener: Callable[[PushToTalkState], None] | None,
    ) -> None:
        self._state_listener = listener

    def handle_button_down(self) -> PushToTalkActionResult:
        if self.mode == "push_to_talk_toggle":
            return self.toggle()
        return self.start_listening()

    def handle_button_up(self) -> PushToTalkActionResult:
        if self.mode == "push_to_talk_toggle":
            return self._reject("toggle_mode_ignores_release")
        return self.finish_listening()

    def press(self) -> PushToTalkActionResult:
        return self.handle_button_down()

    def release(self) -> PushToTalkActionResult:
        return self.handle_button_up()

    def toggle(self) -> PushToTalkActionResult:
        if self._state is PushToTalkState.IDLE:
            return self.start_listening()
        if self._state is PushToTalkState.LISTENING:
            return self.finish_listening()
        if self._state is PushToTalkState.AWAITING_RESPONSE:
            return self.start_listening()
        return self._reject("unsupported_state")

    def start_listening(self) -> PushToTalkActionResult:
        if not self.enabled:
            return self._reject("unsupported_voice_input_mode")
        if self._state is PushToTalkState.LISTENING:
            return self._reject("already_listening")

        self._set_state(PushToTalkState.LISTENING)
        if not self.orchestrator.begin_push_to_talk():
            self._set_state(
                PushToTalkState.ERROR if self.orchestrator.last_error else PushToTalkState.IDLE
            )
            return self._reject("start_failed")

        logger.info("push_to_talk_listening_started", extra={"mode": self.mode})
        return self._accept()

    def finish_listening(self) -> PushToTalkActionResult:
        if self._state is not PushToTalkState.LISTENING:
            return self._reject("not_listening")

        self._set_state(PushToTalkState.AWAITING_RESPONSE)
        if not self.orchestrator.finish_push_to_talk_input():
            self._set_state(
                PushToTalkState.ERROR if self.orchestrator.last_error else PushToTalkState.IDLE
            )
            return self._reject("finish_failed")

        logger.info("push_to_talk_listening_finished", extra={"mode": self.mode})
        return self._accept()

    def handle_realtime_event(self, event: RealtimeEvent) -> None:
        if self._state is not PushToTalkState.AWAITING_RESPONSE:
            return
        if event.is_error:
            self._set_state(PushToTalkState.ERROR)
            self.orchestrator.record_push_to_talk_error(event)
            self.orchestrator.cancel_push_to_talk()
            return
        if event.type == RealtimeEventType.RESPONSE_DONE and not event.is_tool_call:
            self.mark_response_completed()

    def mark_response_completed(self) -> PushToTalkActionResult:
        if self._state is not PushToTalkState.AWAITING_RESPONSE:
            return self._reject("not_awaiting_response")

        self._set_state(PushToTalkState.IDLE)
        self.orchestrator.complete_push_to_talk_response()
        logger.info("push_to_talk_response_completed", extra={"mode": self.mode})
        return self._accept()

    def cancel(self) -> PushToTalkActionResult:
        if self._state is PushToTalkState.IDLE:
            return self._accept()
        self._set_state(PushToTalkState.IDLE)
        self.orchestrator.cancel_push_to_talk()
        logger.info("push_to_talk_cancelled", extra={"mode": self.mode})
        return self._accept()

    def stop(self) -> None:
        self.cancel()

    def close(self) -> None:
        self.orchestrator.remove_push_to_talk_response_listener(self.handle_realtime_event)

    def _accept(self) -> PushToTalkActionResult:
        return PushToTalkActionResult(accepted=True, state=self._state, mode=self.mode)

    def _reject(self, reason: str) -> PushToTalkActionResult:
        logger.info(
            "push_to_talk_action_rejected",
            extra={"reason": reason, "state": self._state.value, "mode": self.mode},
        )
        return PushToTalkActionResult(
            accepted=False,
            state=self._state,
            reason=reason,
            mode=self.mode,
        )

    def _set_state(self, state: PushToTalkState) -> None:
        if self._state is state:
            return
        self._state = state
        if self._state_listener:
            self._state_listener(state)
