from __future__ import annotations

import base64

from atlas.audio.microphone import AudioFrame, FakeMicrophoneInput
from atlas.audio.pipeline import (
    AudioPipeline,
    build_input_audio_buffer_append_event,
    play_realtime_audio_event,
)
from atlas.audio.speaker import FakeSpeakerOutput
from atlas.realtime.client import FakeRealtimeTransport


def test_audio_frame_builds_realtime_input_audio_buffer_append_event() -> None:
    frame = AudioFrame(data=b"atlas-audio", sample_rate=24000, channels=1, sample_width=2)

    event = build_input_audio_buffer_append_event(frame)

    assert event == {
        "type": "input_audio_buffer.append",
        "audio": base64.b64encode(b"atlas-audio").decode("ascii"),
    }


def test_audio_pipeline_sends_microphone_frame_to_fake_realtime_transport() -> None:
    frame = AudioFrame(data=b"\x01\x00", sample_rate=24000, channels=1, sample_width=2)
    microphone = FakeMicrophoneInput([frame])
    speaker = FakeSpeakerOutput()
    transport = FakeRealtimeTransport()
    transport.connect()
    pipeline = AudioPipeline(microphone, speaker, transport)

    pipeline.start()
    sent = pipeline.pump_microphone_once()

    assert sent
    assert transport.sent_events == [build_input_audio_buffer_append_event(frame)]


def test_playback_handler_writes_output_audio_delta_to_fake_speaker() -> None:
    speaker = FakeSpeakerOutput()
    speaker.start()
    payload = b"\x03\x00\x04\x00"

    handled = play_realtime_audio_event(
        {
            "type": "response.output_audio.delta",
            "delta": base64.b64encode(payload).decode("ascii"),
        },
        speaker,
        sample_rate=24000,
        channels=1,
        sample_width=2,
    )

    assert handled
    assert speaker.written_frames[0].data == payload
    assert speaker.written_frames[0].sample_rate == 24000


def test_playback_handler_tolerates_legacy_audio_delta_event() -> None:
    speaker = FakeSpeakerOutput()
    speaker.start()
    payload = b"\x05\x00"

    handled = play_realtime_audio_event(
        {
            "type": "response.audio.delta",
            "delta": base64.b64encode(payload).decode("ascii"),
        },
        speaker,
        sample_rate=24000,
        channels=1,
        sample_width=2,
    )

    assert handled
    assert speaker.written_frames[0].data == payload


def test_unknown_audio_event_does_not_crash_or_write_frame() -> None:
    speaker = FakeSpeakerOutput()
    speaker.start()

    handled = play_realtime_audio_event(
        {"type": "response.output_text.delta", "delta": "Merhaba"},
        speaker,
        sample_rate=24000,
        channels=1,
        sample_width=2,
    )

    assert not handled
    assert speaker.written_frames == []


def test_pipeline_clears_playback_when_user_speech_starts() -> None:
    speaker = FakeSpeakerOutput()
    pipeline = AudioPipeline(
        microphone=FakeMicrophoneInput(),
        speaker=speaker,
        realtime_sink=FakeRealtimeTransport(),
    )
    pipeline.start()
    speaker.write_frame(AudioFrame(data=b"\x01\x00", sample_rate=24000, channels=1, sample_width=2))

    handled = pipeline.handle_realtime_event({"type": "input_audio_buffer.speech_started"})

    assert not handled
    assert speaker.written_frames == []
