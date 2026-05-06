from __future__ import annotations

import logging
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from queue import Empty, Full, Queue
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from atlas.app.config import AtlasConfig

logger = logging.getLogger(__name__)


class AudioDeviceError(RuntimeError):
    pass


@dataclass(frozen=True)
class AudioFrame:
    data: bytes
    sample_rate: int
    channels: int
    sample_width: int
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if not isinstance(self.data, bytes):
            object.__setattr__(self, "data", bytes(self.data))
        if self.sample_rate <= 0:
            raise ValueError("AudioFrame sample_rate must be positive.")
        if self.channels <= 0:
            raise ValueError("AudioFrame channels must be positive.")
        if self.sample_width <= 0:
            raise ValueError("AudioFrame sample_width must be positive.")

    @property
    def duration_seconds(self) -> float:
        bytes_per_second = self.sample_rate * self.channels * self.sample_width
        if bytes_per_second <= 0:
            return 0.0
        return len(self.data) / bytes_per_second


class MicrophoneInput(Protocol):
    @property
    def is_running(self) -> bool:
        raise NotImplementedError

    def start(self) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def read_frame(self) -> AudioFrame | None:
        raise NotImplementedError


@dataclass
class FakeMicrophoneInput:
    frames: Iterable[AudioFrame] | None = None
    _frames: deque[AudioFrame] = field(default_factory=deque, init=False, repr=False)
    _running: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        self._frames.extend(self.frames or [])

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        self._running = True
        logger.info("fake_microphone_started", extra={"queued_frames": len(self._frames)})

    def stop(self) -> None:
        self._running = False
        logger.info("fake_microphone_stopped")

    def read_frame(self) -> AudioFrame | None:
        if not self._running or not self._frames:
            return None
        return self._frames.popleft()

    def queue_frame(self, frame: AudioFrame) -> None:
        self._frames.append(frame)


class PlaceholderMicrophone(FakeMicrophoneInput):
    @property
    def running(self) -> bool:
        return self.is_running


class SoundDeviceMicrophoneInput:
    def __init__(
        self,
        *,
        sample_rate: int = 24000,
        channels: int = 1,
        sample_width: int = 2,
        frame_duration_ms: int = 20,
        device: str | None = None,
        buffer_frames: int = 50,
    ) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self.sample_width = sample_width
        self.frame_duration_ms = frame_duration_ms
        self.device = device or None
        self.buffer_frames = buffer_frames
        self._queue: Queue[bytes] = Queue(maxsize=max(1, buffer_frames))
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
            raise AudioDeviceError("Real microphone requires sounddevice.") from exc

        dtype = _dtype_for_sample_width(self.sample_width)
        blocksize = max(1, int(self.sample_rate * self.frame_duration_ms / 1000))
        try:
            self._stream = sd.RawInputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype=dtype,
                blocksize=blocksize,
                device=self.device,
                callback=self._capture_callback,
            )
            self._stream.start()
        except Exception as exc:
            self._stream = None
            raise AudioDeviceError("Microphone could not start.") from exc

        self._running = True
        logger.info(
            "sounddevice_microphone_started",
            extra={
                "sample_rate": self.sample_rate,
                "channels": self.channels,
                "sample_width": self.sample_width,
                "frame_duration_ms": self.frame_duration_ms,
                "device": self.device,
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
            logger.exception("sounddevice_microphone_stop_failed")

    def read_frame(self) -> AudioFrame | None:
        if not self._running:
            return None
        try:
            data = self._queue.get_nowait()
        except Empty:
            return None

        return AudioFrame(
            data=data,
            sample_rate=self.sample_rate,
            channels=self.channels,
            sample_width=self.sample_width,
        )

    def _capture_callback(
        self,
        indata: object,
        frames: int,
        time_info: object,
        status: object,
    ) -> None:
        _ = frames, time_info
        if status:
            logger.debug("sounddevice_microphone_status", extra={"status": str(status)})

        data = bytes(indata)
        try:
            self._queue.put_nowait(data)
        except Full:
            try:
                self._queue.get_nowait()
            except Empty:
                pass
            self._queue.put_nowait(data)


def create_microphone_input(config: AtlasConfig) -> MicrophoneInput:
    if config.audio_fake_mode:
        return FakeMicrophoneInput()

    return SoundDeviceMicrophoneInput(
        sample_rate=config.audio_sample_rate,
        channels=config.audio_channels,
        sample_width=config.audio_sample_width,
        frame_duration_ms=config.audio_frame_duration_ms,
        device=config.audio_input_device,
        buffer_frames=config.audio_buffer_frames,
    )


def _dtype_for_sample_width(sample_width: int) -> str:
    if sample_width == 1:
        return "int8"
    if sample_width == 2:
        return "int16"
    if sample_width == 4:
        return "int32"
    raise ValueError("Only 8-bit, 16-bit and 32-bit PCM sample widths are supported.")
