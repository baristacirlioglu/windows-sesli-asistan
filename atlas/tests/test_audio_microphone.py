from __future__ import annotations

from datetime import UTC, datetime

import pytest

from atlas.audio.microphone import AudioFrame, FakeMicrophoneInput


def test_audio_frame_metadata_and_duration() -> None:
    timestamp = datetime(2026, 5, 4, tzinfo=UTC)

    frame = AudioFrame(
        data=b"\x01\x00\x02\x00",
        sample_rate=24000,
        channels=1,
        sample_width=2,
        timestamp=timestamp,
    )

    assert frame.data == b"\x01\x00\x02\x00"
    assert frame.sample_rate == 24000
    assert frame.channels == 1
    assert frame.sample_width == 2
    assert frame.timestamp == timestamp
    assert frame.duration_seconds == pytest.approx(2 / 24000)


def test_audio_frame_rejects_invalid_metadata() -> None:
    with pytest.raises(ValueError):
        AudioFrame(data=b"\x00", sample_rate=0, channels=1, sample_width=2)


def test_fake_microphone_start_stop_and_read_frame() -> None:
    frame = AudioFrame(data=b"\x01\x02", sample_rate=24000, channels=1, sample_width=2)
    microphone = FakeMicrophoneInput([frame])

    assert not microphone.is_running
    assert microphone.read_frame() is None

    microphone.start()
    assert microphone.is_running
    assert microphone.read_frame() == frame
    assert microphone.read_frame() is None

    microphone.queue_frame(frame)
    assert microphone.read_frame() == frame

    microphone.stop()
    assert not microphone.is_running
    microphone.queue_frame(frame)
    assert microphone.read_frame() is None
