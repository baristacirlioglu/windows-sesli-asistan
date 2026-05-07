from __future__ import annotations

import logging
from dataclasses import dataclass, field
from queue import Empty, Full, Queue
from threading import Lock
from typing import TYPE_CHECKING, Protocol

from atlas.audio.microphone import AudioDeviceError, AudioFrame, _dtype_for_sample_width

if TYPE_CHECKING:
    from atlas.app.config import AtlasConfig

logger = logging.getLogger(__name__)


class SpeakerOutput(Protocol):
    @property
    def is_running(self) -> bool:
        raise NotImplementedError

    def start(self) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def write_frame(self, frame: AudioFrame) -> None:
        raise NotImplementedError

    def clear(self) -> None:
        raise NotImplementedError


@dataclass
class FakeSpeakerOutput:
    _frames: list[AudioFrame] = field(default_factory=list, init=False, repr=False)
    _running: bool = field(default=False, init=False, repr=False)

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def written_frames(self) -> list[AudioFrame]:
        return list(self._frames)

    def start(self) -> None:
        self._running = True
        logger.info("fake_speaker_started")

    def stop(self) -> None:
        self._running = False
        logger.info("fake_speaker_stopped")

    def write_frame(self, frame: AudioFrame) -> None:
        if not self._running:
            raise RuntimeError("Fake speaker output is not running.")
        self._frames.append(frame)

    def clear(self) -> None:
        self._frames.clear()


class PlaceholderSpeaker(FakeSpeakerOutput):
    def speak(self, text: str) -> None:
        _ = text


class SoundDeviceSpeakerOutput:
    def __init__(
        self,
        *,
        sample_rate: int = 24000,
        channels: int = 1,
        sample_width: int = 2,
        device: str | None = None,
        jitter_buffer_ms: int = 180,
    ) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self.sample_width = sample_width
        self.device = device or None
        self.jitter_buffer_ms = max(0, int(jitter_buffer_ms))
        self._queue: Queue[bytes] = Queue(maxsize=500)
        self._pending = bytearray()
        self._pending_lock = Lock()
        self._playback_ready = False
        self._stream: object | None = None
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        if self._running:
            return

        try:
            import sounddevice as sd
        except ImportError as exc:
            raise AudioDeviceError("Real speaker output requires sounddevice.") from exc

        dtype = _dtype_for_sample_width(self.sample_width)
        try:
            self._stream = sd.RawOutputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype=dtype,
                device=self.device,
                callback=self._playback_callback,
            )
            self._stream.start()
        except Exception as exc:
            self._stream = None
            raise AudioDeviceError("Speaker could not start.") from exc

        self._running = True
        logger.info(
            "sounddevice_speaker_started",
            extra={
                "sample_rate": self.sample_rate,
                "channels": self.channels,
                "sample_width": self.sample_width,
                "device": self.device,
                "jitter_buffer_ms": self.jitter_buffer_ms,
            },
        )

    def stop(self) -> None:
        stream = self._stream
        self._stream = None
        self._running = False
        if stream is None:
            return

        try:
            stream.stop()
            stream.close()
        except Exception:
            logger.exception("sounddevice_speaker_stop_failed")
        finally:
            self.clear()

    def write_frame(self, frame: AudioFrame) -> None:
        if not self._running or self._stream is None:
            raise AudioDeviceError("Speaker output stream is not running.")
        if frame.sample_rate != self.sample_rate:
            raise AudioDeviceError("Audio frame sample rate does not match speaker output.")
        if frame.channels != self.channels:
            raise AudioDeviceError("Audio frame channel count does not match speaker output.")
        if frame.sample_width != self.sample_width:
            raise AudioDeviceError("Audio frame sample width does not match speaker output.")

        try:
            self._queue.put_nowait(frame.data)
        except Full:
            try:
                self._queue.get_nowait()
            except Empty:
                pass
            self._queue.put_nowait(frame.data)

    def clear(self) -> None:
        while True:
            try:
                self._queue.get_nowait()
            except Empty:
                break
        with self._pending_lock:
            self._pending.clear()
            self._playback_ready = False

    def _playback_callback(
        self,
        outdata: object,
        frames: int,
        time_info: object,
        status: object,
    ) -> None:
        _ = time_info
        if status:
            logger.debug("sounddevice_speaker_status", extra={"status": str(status)})

        target_size = max(0, int(frames) * self.channels * self.sample_width)
        with self._pending_lock:
            self._drain_queue_to_pending()
            prebuffer_size = self._jitter_buffer_size_bytes()
            if not self._playback_ready and len(self._pending) < prebuffer_size:
                outdata[:] = b"\x00" * target_size
                return

            self._playback_ready = True
            payload = bytearray()
            while len(payload) < target_size:
                if self._pending:
                    take = min(target_size - len(payload), len(self._pending))
                    payload.extend(self._pending[:take])
                    del self._pending[:take]
                    continue

                self._drain_queue_to_pending()
                if not self._pending:
                    break

            if len(payload) < target_size:
                payload.extend(b"\x00" * (target_size - len(payload)))
                self._playback_ready = False

        outdata[:] = bytes(payload)

    def _drain_queue_to_pending(self) -> None:
        while True:
            try:
                self._pending.extend(self._queue.get_nowait())
            except Empty:
                return

    def _jitter_buffer_size_bytes(self) -> int:
        bytes_per_second = self.sample_rate * self.channels * self.sample_width
        return int(bytes_per_second * self.jitter_buffer_ms / 1000)


def create_speaker_output(config: AtlasConfig) -> SpeakerOutput:
    if config.audio_fake_mode:
        return FakeSpeakerOutput()

    return SoundDeviceSpeakerOutput(
        sample_rate=config.audio_sample_rate,
        channels=config.audio_channels,
        sample_width=config.audio_sample_width,
        device=config.audio_output_device,
        jitter_buffer_ms=config.audio_output_jitter_buffer_ms,
    )
