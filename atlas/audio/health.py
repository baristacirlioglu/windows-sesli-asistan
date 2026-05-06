from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from atlas.app.errors import technical_error_message
from atlas.audio.microphone import AudioDeviceError, AudioFrame, MicrophoneInput
from atlas.audio.speaker import SpeakerOutput

if TYPE_CHECKING:
    from atlas.app.config import AtlasConfig


SUPPORTED_SAMPLE_WIDTHS = {1, 2, 4}
logger = logging.getLogger(__name__)


class LiveAudioCheckStatus(StrEnum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    SKIP = "skip"


@dataclass(frozen=True)
class LiveAudioCheck:
    check_id: str
    label: str
    status: LiveAudioCheckStatus
    user_message: str
    technical_detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["status"] = self.status.value
        return payload


@dataclass(frozen=True)
class LiveAudioChecklist:
    fake_mode: bool
    sample_rate: int
    channels: int
    sample_width: int
    frame_duration_ms: int
    buffer_frames: int
    output_jitter_buffer_ms: int
    input_device: str | None = None
    output_device: str | None = None
    checks: tuple[LiveAudioCheck, ...] = field(default_factory=tuple)

    @property
    def has_failures(self) -> bool:
        return any(check.status is LiveAudioCheckStatus.FAIL for check in self.checks)

    @property
    def summary_label(self) -> str:
        if self.has_failures:
            return "Audio needs attention"
        if self.fake_mode:
            return "Fake audio active"
        return "Real audio ready"

    @property
    def format_label(self) -> str:
        return audio_format_label(
            self.sample_rate,
            self.channels,
            self.sample_width,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "fake_mode": self.fake_mode,
            "sample_rate": self.sample_rate,
            "channels": self.channels,
            "sample_width": self.sample_width,
            "frame_duration_ms": self.frame_duration_ms,
            "buffer_frames": self.buffer_frames,
            "output_jitter_buffer_ms": self.output_jitter_buffer_ms,
            "input_device": self.input_device,
            "output_device": self.output_device,
            "summary_label": self.summary_label,
            "format_label": self.format_label,
            "has_failures": self.has_failures,
            "checks": [check.to_dict() for check in self.checks],
        }

    def to_status_summary(self) -> dict[str, Any]:
        return {
            "label": self.summary_label,
            "format": self.format_label,
            "fake_mode": self.fake_mode,
            "input_device": self.input_device or "System default input",
            "output_device": self.output_device or "System default output",
            "buffer_frames": self.buffer_frames,
            "output_jitter_buffer_ms": self.output_jitter_buffer_ms,
            "has_failures": self.has_failures,
            "checks": [check.to_dict() for check in self.checks],
        }


def build_live_audio_checklist(
    config: AtlasConfig,
    *,
    microphone: MicrophoneInput | None = None,
    speaker: SpeakerOutput | None = None,
    check_streams: bool = False,
) -> LiveAudioChecklist:
    checks: list[LiveAudioCheck] = [
        _audio_mode_check(config),
        _sample_format_check(config),
        _input_device_check(config),
        _output_device_check(config),
        _buffer_visibility_check(config),
    ]

    if check_streams:
        checks.append(
            _probe_component(
                check_id="microphone_start",
                label="Microphone start",
                component=microphone,
                component_factory=lambda: _create_microphone(config),
                success_message="Microphone started.",
                failure_message="Microphone could not start.",
            )
        )
        checks.append(
            _probe_component(
                check_id="speaker_start",
                label="Speaker start",
                component=speaker,
                component_factory=lambda: _create_speaker(config),
                success_message="Speaker started.",
                failure_message="Speaker could not start.",
            )
        )
    else:
        checks.extend(
            (
                LiveAudioCheck(
                    "microphone_start",
                    "Microphone start",
                    LiveAudioCheckStatus.SKIP,
                    "Start check not attempted.",
                    "Run with --live-audio-check-start-streams for a manual stream probe.",
                ),
                LiveAudioCheck(
                    "speaker_start",
                    "Speaker start",
                    LiveAudioCheckStatus.SKIP,
                    "Start check not attempted.",
                    "Run with --live-audio-check-start-streams for a manual stream probe.",
                ),
            )
        )

    return LiveAudioChecklist(
        fake_mode=config.audio_fake_mode,
        sample_rate=config.audio_sample_rate,
        channels=config.audio_channels,
        sample_width=config.audio_sample_width,
        frame_duration_ms=config.audio_frame_duration_ms,
        buffer_frames=config.audio_buffer_frames,
        output_jitter_buffer_ms=config.audio_output_jitter_buffer_ms,
        input_device=config.audio_input_device,
        output_device=config.audio_output_device,
        checks=tuple(checks),
    )


def ensure_audio_frame_format(
    frame: AudioFrame,
    *,
    sample_rate: int,
    channels: int,
    sample_width: int,
    source: str,
) -> None:
    if (
        frame.sample_rate == sample_rate
        and frame.channels == channels
        and frame.sample_width == sample_width
    ):
        return

    expected = audio_format_label(sample_rate, channels, sample_width)
    actual = audio_format_label(frame.sample_rate, frame.channels, frame.sample_width)
    raise AudioDeviceError(
        f"Audio format mismatch for {source}: expected {expected}; got {actual}."
    )


def audio_format_label(sample_rate: int, channels: int, sample_width: int) -> str:
    return f"{sample_rate} Hz, {channels} channel, {sample_width * 8}-bit PCM"


def _audio_mode_check(config: AtlasConfig) -> LiveAudioCheck:
    if config.audio_fake_mode:
        return LiveAudioCheck(
            "audio_mode",
            "Audio mode",
            LiveAudioCheckStatus.WARN,
            "Fake audio is active for safe tests.",
            "Set ATLAS_AUDIO_FAKE_MODE=false for manual real audio smoke.",
        )
    return LiveAudioCheck(
        "audio_mode",
        "Audio mode",
        LiveAudioCheckStatus.PASS,
        "Real audio mode is selected.",
    )


def _sample_format_check(config: AtlasConfig) -> LiveAudioCheck:
    invalid: list[str] = []
    if config.audio_sample_rate <= 0:
        invalid.append("sample rate must be positive")
    if config.audio_channels <= 0:
        invalid.append("channels must be positive")
    if config.audio_sample_width not in SUPPORTED_SAMPLE_WIDTHS:
        invalid.append("sample width must be 1, 2 or 4 bytes")
    if config.audio_frame_duration_ms <= 0:
        invalid.append("frame duration must be positive")

    detail = audio_format_label(
        config.audio_sample_rate,
        config.audio_channels,
        config.audio_sample_width,
    )
    if invalid:
        return LiveAudioCheck(
            "sample_format",
            "Sample format",
            LiveAudioCheckStatus.FAIL,
            "Audio format is not supported.",
            "; ".join(invalid),
        )
    return LiveAudioCheck(
        "sample_format",
        "Sample format",
        LiveAudioCheckStatus.PASS,
        "Audio format is consistent.",
        detail,
    )


def _input_device_check(config: AtlasConfig) -> LiveAudioCheck:
    if config.audio_input_device:
        return LiveAudioCheck(
            "input_device",
            "Input device",
            LiveAudioCheckStatus.PASS,
            f"Input device selected: {config.audio_input_device}",
        )
    return LiveAudioCheck(
        "input_device",
        "Input device",
        LiveAudioCheckStatus.WARN,
        "Using system default input device.",
    )


def _output_device_check(config: AtlasConfig) -> LiveAudioCheck:
    if config.audio_output_device:
        return LiveAudioCheck(
            "output_device",
            "Output device",
            LiveAudioCheckStatus.PASS,
            f"Output device selected: {config.audio_output_device}",
        )
    return LiveAudioCheck(
        "output_device",
        "Output device",
        LiveAudioCheckStatus.WARN,
        "Using system default output device.",
    )


def _buffer_visibility_check(config: AtlasConfig) -> LiveAudioCheck:
    if config.audio_buffer_frames <= 0:
        return LiveAudioCheck(
            "buffers",
            "Buffers and jitter",
            LiveAudioCheckStatus.FAIL,
            "Audio buffer size is not valid.",
            "ATLAS_AUDIO_BUFFER_FRAMES must be greater than zero.",
        )
    if config.audio_output_jitter_buffer_ms < 0:
        return LiveAudioCheck(
            "buffers",
            "Buffers and jitter",
            LiveAudioCheckStatus.FAIL,
            "Speaker jitter buffer is not valid.",
            "ATLAS_AUDIO_OUTPUT_JITTER_BUFFER_MS must be zero or greater.",
        )
    if config.audio_output_jitter_buffer_ms == 0:
        return LiveAudioCheck(
            "buffers",
            "Buffers and jitter",
            LiveAudioCheckStatus.WARN,
            "Speaker jitter buffer is disabled.",
            f"Input buffer frames: {config.audio_buffer_frames}.",
        )
    return LiveAudioCheck(
        "buffers",
        "Buffers and jitter",
        LiveAudioCheckStatus.PASS,
        (
            f"Input buffer {config.audio_buffer_frames} frames; "
            f"speaker jitter {config.audio_output_jitter_buffer_ms} ms."
        ),
    )


def _probe_component(
    *,
    check_id: str,
    label: str,
    component: object | None,
    component_factory: Callable[[], object],
    success_message: str,
    failure_message: str,
) -> LiveAudioCheck:
    active_component: object | None = None
    try:
        active_component = component if component is not None else component_factory()
        active_component.start()
    except Exception as exc:
        return LiveAudioCheck(
            check_id,
            label,
            LiveAudioCheckStatus.FAIL,
            failure_message,
            technical_error_message(exc),
        )
    finally:
        try:
            if active_component is not None and getattr(active_component, "is_running", False):
                active_component.stop()
        except Exception:
            logger.debug("audio_probe_stop_failed", exc_info=True)

    return LiveAudioCheck(check_id, label, LiveAudioCheckStatus.PASS, success_message)


def _create_microphone(config: AtlasConfig) -> MicrophoneInput:
    from atlas.audio.microphone import create_microphone_input

    return create_microphone_input(config)


def _create_speaker(config: AtlasConfig) -> SpeakerOutput:
    from atlas.audio.speaker import create_speaker_output

    return create_speaker_output(config)
