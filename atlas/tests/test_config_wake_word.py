from __future__ import annotations

from atlas.app.config import load_config


def test_load_config_reads_wake_word_provider_settings(tmp_path, monkeypatch) -> None:
    for key in (
        "ATLAS_WAKE_WORD_MODEL_PATH",
        "ATLAS_WAKE_WORD_INFERENCE_FRAMEWORK",
        "ATLAS_WAKE_WORD_ALLOW_MOCK_FALLBACK",
    ):
        monkeypatch.delenv(key, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "ATLAS_WAKE_WORD_MODEL_PATH=C:/atlas/models/hey_atlas.onnx",
                "ATLAS_WAKE_WORD_INFERENCE_FRAMEWORK=ONNX",
                "ATLAS_WAKE_WORD_ALLOW_MOCK_FALLBACK=false",
            ]
        ),
        encoding="utf-8",
    )

    config = load_config(env_file)

    assert config.wake_word_model_path == "C:/atlas/models/hey_atlas.onnx"
    assert config.wake_word_inference_framework == "onnx"
    assert not config.wake_word_allow_mock_fallback
