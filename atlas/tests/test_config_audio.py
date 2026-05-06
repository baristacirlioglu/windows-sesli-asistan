from __future__ import annotations

from atlas.app.config import load_config


def test_load_config_reads_audio_settings(tmp_path, monkeypatch) -> None:
    for key in (
        "ATLAS_AUDIO_SAMPLE_RATE",
        "ATLAS_AUDIO_CHANNELS",
        "ATLAS_AUDIO_SAMPLE_WIDTH",
        "ATLAS_AUDIO_FRAME_DURATION_MS",
        "ATLAS_AUDIO_BUFFER_FRAMES",
        "ATLAS_AUDIO_OUTPUT_JITTER_BUFFER_MS",
        "ATLAS_AUDIO_INPUT_DEVICE",
        "ATLAS_AUDIO_OUTPUT_DEVICE",
        "ATLAS_AUDIO_FAKE_MODE",
    ):
        monkeypatch.delenv(key, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "ATLAS_AUDIO_SAMPLE_RATE=16000",
                "ATLAS_AUDIO_CHANNELS=2",
                "ATLAS_AUDIO_SAMPLE_WIDTH=2",
                "ATLAS_AUDIO_FRAME_DURATION_MS=40",
                "ATLAS_AUDIO_BUFFER_FRAMES=10",
                "ATLAS_AUDIO_OUTPUT_JITTER_BUFFER_MS=220",
                "ATLAS_AUDIO_INPUT_DEVICE=mic-1",
                "ATLAS_AUDIO_OUTPUT_DEVICE=speaker-1",
                "ATLAS_AUDIO_FAKE_MODE=false",
            ]
        ),
        encoding="utf-8",
    )

    config = load_config(env_file)

    assert config.audio_sample_rate == 16000
    assert config.audio_channels == 2
    assert config.audio_sample_width == 2
    assert config.audio_frame_duration_ms == 40
    assert config.audio_buffer_frames == 10
    assert config.audio_output_jitter_buffer_ms == 220
    assert config.audio_input_device == "mic-1"
    assert config.audio_output_device == "speaker-1"
    assert not config.audio_fake_mode
