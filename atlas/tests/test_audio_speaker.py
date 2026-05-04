from __future__ import annotations

import pytest

from atlas.audio.microphone import AudioFrame
from atlas.audio.speaker import FakeSpeakerOutput


def test_fake_speaker_start_stop_and_write_frame() -> None:
    frame = AudioFrame(data=b"\x01\x02", sample_rate=24000, channels=1, sample_width=2)
    speaker = FakeSpeakerOutput()

    assert not speaker.is_running
    with pytest.raises(RuntimeError):
        speaker.write_frame(frame)

    speaker.start()
    speaker.write_frame(frame)

    assert speaker.is_running
    assert speaker.written_frames == [frame]

    speaker.stop()
    assert not speaker.is_running


def test_fake_speaker_clear_removes_written_frames() -> None:
    frame = AudioFrame(data=b"\x01\x02", sample_rate=24000, channels=1, sample_width=2)
    speaker = FakeSpeakerOutput()
    speaker.start()
    speaker.write_frame(frame)

    speaker.clear()

    assert speaker.written_frames == []
