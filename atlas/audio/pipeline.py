from __future__ import annotations

import base64
import binascii
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from atlas.audio.health import ensure_audio_frame_format
from atlas.audio.microphone import AudioFrame, MicrophoneInput
from atlas.audio.speaker import SpeakerOutput
from atlas.realtime.events import RealtimeEvent

logger = logging.getLogger(__name__)

INPUT_AUDIO_BUFFER_APPEND_EVENT = "input_audio_buffer.append"
INPUT_AUDIO_BUFFER_CLEAR_EVENT = "input_audio_buffer.clear"
INPUT_AUDIO_BUFFER_COMMIT_EVENT = "input_audio_buffer.commit"
INPUT_AUDIO_BUFFER_SPEECH_STARTED_EVENT = "input_audio_buffer.speech_started"
OUTPUT_AUDIO_DELTA_EVENT = "response.output_audio.delta"
LEGACY_OUTPUT_AUDIO_DELTA_EVENT = "response.audio.delta"
SUPPORTED_OUTPUT_AUDIO_DELTA_EVENTS = {
    OUTPUT_AUDIO_DELTA_EVENT,
    LEGACY_OUTPUT_AUDIO_DELTA_EVENT,
}


class RealtimeEventSink(Protocol):
    def send_event(self, event: dict[str, Any]) -> None:
        raise NotImplementedError


def build_input_audio_buffer_append_event(frame: AudioFrame) -> dict[str, Any]:
    return {
        "type": INPUT_AUDIO_BUFFER_APPEND_EVENT,
        "audio": base64.b64encode(frame.data).decode("ascii"),
    }


def decode_audio_delta_event(
    event: RealtimeEvent | Mapping[str, Any],
    *,
    sample_rate: int,
    channels: int,
    sample_width: int,
) -> AudioFrame | None:
    raw_event = event.raw_event if isinstance(event, RealtimeEvent) else dict(event)
    event_type = raw_event.get("type")
    if event_type not in SUPPORTED_OUTPUT_AUDIO_DELTA_EVENTS:
        logger.debug("audio_playback_event_ignored", extra={"event_type": event_type})
        return None

    delta = raw_event.get("delta")
    if not isinstance(delta, str) or not delta.strip():
        logger.warning("audio_playback_delta_missing", extra={"event_type": event_type})
        return None

    try:
        data = base64.b64decode(delta, validate=True)
    except (binascii.Error, ValueError):
        logger.warning("audio_playback_delta_invalid_base64", extra={"event_type": event_type})
        return None

    return AudioFrame(
        data=data,
        sample_rate=sample_rate,
        channels=channels,
        sample_width=sample_width,
    )


def play_realtime_audio_event(
    event: RealtimeEvent | Mapping[str, Any],
    speaker: SpeakerOutput,
    *,
    sample_rate: int,
    channels: int,
    sample_width: int,
) -> bool:
    frame = decode_audio_delta_event(
        event,
        sample_rate=sample_rate,
        channels=channels,
        sample_width=sample_width,
    )
    if frame is None:
        return False

    speaker.write_frame(frame)
    return True


@dataclass
class AudioPipeline:
    microphone: MicrophoneInput
    speaker: SpeakerOutput
    realtime_sink: RealtimeEventSink
    sample_rate: int = 24000
    channels: int = 1
    sample_width: int = 2
    _running: bool = field(default=False, init=False, repr=False)
    _input_enabled: bool = field(default=False, init=False, repr=False)

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_input_enabled(self) -> bool:
        return self._running and self._input_enabled and self.microphone.is_running

    def start(self) -> None:
        if self._running and self._input_enabled:
            return

        if self._running and not self._input_enabled:
            self.microphone.start()
            self._input_enabled = True
            logger.info("audio_pipeline_input_resumed")
            return

        self.microphone.start()
        try:
            self.speaker.start()
        except Exception:
            self.microphone.stop()
            raise
        self._running = True
        self._input_enabled = True
        logger.info("audio_pipeline_started")

    def stop(self) -> None:
        if not self._running:
            return
        try:
            if self._input_enabled or self.microphone.is_running:
                self.microphone.stop()
        finally:
            self.speaker.stop()
            self._input_enabled = False
            self._running = False
            logger.info("audio_pipeline_stopped")

    def pause_input(self) -> None:
        if not self._running or not self._input_enabled:
            return
        self.microphone.stop()
        self._input_enabled = False
        logger.info("audio_pipeline_input_paused")

    def pump_microphone_once(self) -> bool:
        if not self._running or not self._input_enabled:
            return False

        frame = self.microphone.read_frame()
        if frame is None:
            return False

        ensure_audio_frame_format(
            frame,
            sample_rate=self.sample_rate,
            channels=self.channels,
            sample_width=self.sample_width,
            source="microphone",
        )
        self.realtime_sink.send_event(build_input_audio_buffer_append_event(frame))
        return True

    def handle_realtime_event(self, event: RealtimeEvent | Mapping[str, Any]) -> bool:
        if not self._running:
            return False

        raw_event = event.raw_event if isinstance(event, RealtimeEvent) else dict(event)
        if raw_event.get("type") == INPUT_AUDIO_BUFFER_SPEECH_STARTED_EVENT:
            self.speaker.clear()
            logger.info("audio_playback_cleared_for_user_speech")
            return False

        return play_realtime_audio_event(
            event,
            self.speaker,
            sample_rate=self.sample_rate,
            channels=self.channels,
            sample_width=self.sample_width,
        )
