from __future__ import annotations

import logging
from dataclasses import dataclass, field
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
    ) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self.sample_width = sample_width
        self.device = device or None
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
            raise AudioDeviceError("sounddevice is required for real speaker output.") from exc

        dtype = _dtype_for_sample_width(self.sample_width)
        try:
            self._stream = sd.RawOutputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype=dtype,
                device=self.device,
            )
            self._stream.start()
        except Exception as exc:
            self._stream = None
            raise AudioDeviceError("Could not start speaker output stream.") from exc

        self._running = True
        logger.info(
            "sounddevice_speaker_started",
            extra={
                "sample_rate": self.sample_rate,
                "channels": self.channels,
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
            logger.exception("sounddevice_speaker_stop_failed")

    def write_frame(self, frame: AudioFrame) -> None:
        if not self._running or self._stream is None:
            raise AudioDeviceError("Speaker output stream is not running.")
        if frame.sample_rate != self.sample_rate:
            raise AudioDeviceError("Audio frame sample rate does not match speaker output.")
        if frame.channels != self.channels:
            raise AudioDeviceError("Audio frame channel count does not match speaker output.")
        if frame.sample_width != self.sample_width:
            raise AudioDeviceError("Audio frame sample width does not match speaker output.")

        self._stream.write(frame.data)


def create_speaker_output(config: AtlasConfig) -> SpeakerOutput:
    if config.audio_fake_mode:
        return FakeSpeakerOutput()

    return SoundDeviceSpeakerOutput(
        sample_rate=config.audio_sample_rate,
        channels=config.audio_channels,
        sample_width=config.audio_sample_width,
        device=config.audio_output_device,
    )
