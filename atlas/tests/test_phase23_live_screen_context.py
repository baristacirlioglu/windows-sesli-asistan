from __future__ import annotations

from atlas.app.config import load_config
from atlas.app.main import build_default_registry
from atlas.tools.screen_observe import ScreenObserveTool
from atlas.vision.context import ScreenContextObserver, ScreenContextSettings
from atlas.vision.models import ActiveWindowMetadata, Bounds, TextBlock
from atlas.vision.ocr import FakeScreenTextProvider
from atlas.vision.screen_capture import FakeScreenCaptureProvider
from atlas.vision.window_context import FakeWindowMetadataProvider


def test_screen_observe_disabled_never_calls_capture_or_window_provider() -> None:
    capture = FakeScreenCaptureProvider()
    window = FakeWindowMetadataProvider()
    text = FakeScreenTextProvider()
    observer = ScreenContextObserver(
        settings=ScreenContextSettings(enabled=False),
        capture_provider=capture,
        window_provider=window,
        text_provider=text,
    )
    tool = ScreenObserveTool(observer=observer)

    result = tool.run({})

    assert not result.success
    assert result.error == "ATLAS_SCREEN_CONTEXT_ENABLED is false."
    assert result.data["screen_context_enabled"] is False
    assert result.data["screen_context_state"] == "off"
    assert result.data["runtime_state"] == "disabled"
    assert result.data["observe_attempted"] is False
    assert result.data["screenshot"]["captured"] is False
    assert capture.calls == 0
    assert window.calls == 0
    assert text.calls == 0


def test_screen_observe_pause_and_resume_controls_provider_calls() -> None:
    capture = FakeScreenCaptureProvider()
    window = FakeWindowMetadataProvider()
    text = FakeScreenTextProvider()
    observer = ScreenContextObserver(
        settings=ScreenContextSettings(enabled=True),
        capture_provider=capture,
        window_provider=window,
        text_provider=text,
    )
    tool = ScreenObserveTool(observer=observer)

    observer.pause()
    paused = tool.run({})

    assert not paused.success
    assert paused.error == "Screen context is paused."
    assert paused.data["screen_context_enabled"] is True
    assert paused.data["screen_context_paused"] is True
    assert paused.data["screen_context_state"] == "paused"
    assert paused.data["runtime_state"] == "paused"
    assert paused.data["observe_attempted"] is False
    assert capture.calls == 0
    assert window.calls == 0
    assert text.calls == 0

    observer.resume()
    resumed = tool.run({})

    assert resumed.success
    assert resumed.data["screen_context_paused"] is False
    assert resumed.data["screen_context_state"] == "on"
    assert resumed.data["runtime_state"] == "running"
    assert resumed.data["observe_attempted"] is True
    assert capture.calls == 1
    assert window.calls == 1
    assert text.calls == 1


def test_screen_observe_fake_provider_returns_masked_window_and_text_metadata() -> None:
    capture = FakeScreenCaptureProvider(width=1440, height=900, byte_size=1024)
    window = FakeWindowMetadataProvider(
        window=ActiveWindowMetadata(
            title="Project token=abc123456 should be hidden",
            process_name="spotify.exe",
            bounds=Bounds(x=10, y=20, width=900, height=700),
            monitor_id="monitor-2",
        )
    )
    text = FakeScreenTextProvider(
        text_blocks=(
            TextBlock(
                text="Search password=hunter2 sk-1234567890abcd",
                bounds=Bounds(x=40, y=60, width=260, height=32),
                confidence=0.87,
            ),
        )
    )
    observer = ScreenContextObserver(
        settings=ScreenContextSettings(enabled=True, max_text_blocks=5),
        capture_provider=capture,
        window_provider=window,
        text_provider=text,
    )
    tool = ScreenObserveTool(observer=observer)

    result = tool.run({})

    assert result.success
    assert result.data["screen_context_enabled"] is True
    assert result.data["observe_attempted"] is True
    assert result.data["active_window"]["process_name"] == "spotify.exe"
    assert result.data["active_window"]["bounds"] == {
        "x": 10,
        "y": 20,
        "width": 900,
        "height": 700,
    }
    title_preview = result.data["active_window"]["title_preview"]["preview"]
    text_preview = result.data["text_blocks"][0]["text_preview"]["preview"]
    assert "[REDACTED]" in title_preview
    assert "[REDACTED]" in text_preview
    assert "abc123456" not in title_preview
    assert "hunter2" not in text_preview
    assert result.data["screenshot"]["metadata"]["width"] == 1440
    assert result.data["screenshot"]["metadata"]["frame_bytes_included"] is False
    assert result.data["screenshot"]["full_frame_included"] is False
    assert result.data["privacy"]["persistent_recording"] is False


def test_screen_observe_limits_text_blocks_and_keeps_frame_metadata_only() -> None:
    text = FakeScreenTextProvider(
        text_blocks=(
            TextBlock("one", Bounds(0, 0, 10, 10)),
            TextBlock("two", Bounds(0, 10, 10, 10)),
            TextBlock("three", Bounds(0, 20, 10, 10)),
        )
    )
    observer = ScreenContextObserver(
        settings=ScreenContextSettings(enabled=True, max_text_blocks=3),
        text_provider=text,
    )
    tool = ScreenObserveTool(observer=observer)

    result = tool.run({"max_text_blocks": 2})

    assert result.success
    assert len(result.data["text_blocks"]) == 2
    assert result.data["text_block_count"] == 2
    assert "image_bytes" not in result.data["screenshot"]
    assert "raw_bytes" not in result.data["screenshot"]

    capped = tool.run({"max_text_blocks": 200})

    assert capped.success
    assert len(capped.data["text_blocks"]) == 3


def test_screen_observe_unsupported_provider_does_not_capture(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ATLAS_SCREEN_CONTEXT_ENABLED", raising=False)
    monkeypatch.delenv("ATLAS_SCREEN_CAPTURE_PROVIDER", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "ATLAS_SCREEN_CONTEXT_ENABLED=true\nATLAS_SCREEN_CAPTURE_PROVIDER=mss\n",
        encoding="utf-8",
    )
    config = load_config(env_file)
    tool = ScreenObserveTool(config=config)

    result = tool.run({})

    assert not result.success
    assert result.data["provider_available"] is False
    assert result.data["observe_attempted"] is False
    assert result.data["screenshot"]["captured"] is False


def test_config_reads_phase23_screen_context_settings(tmp_path, monkeypatch) -> None:
    for key in (
        "ATLAS_SCREEN_CONTEXT_ENABLED",
        "ATLAS_SCREEN_CAPTURE_PROVIDER",
        "ATLAS_SCREEN_OBSERVE_INTERVAL_MS",
        "ATLAS_SCREEN_MAX_FRAME_BYTES",
        "ATLAS_SCREEN_MAX_TEXT_BLOCKS",
        "ATLAS_SCREEN_MAX_METADATA_ITEMS",
    ):
        monkeypatch.delenv(key, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            (
                "ATLAS_SCREEN_CONTEXT_ENABLED=true",
                "ATLAS_SCREEN_CAPTURE_PROVIDER=fake",
                "ATLAS_SCREEN_OBSERVE_INTERVAL_MS=750",
                "ATLAS_SCREEN_MAX_FRAME_BYTES=4096",
                "ATLAS_SCREEN_MAX_TEXT_BLOCKS=7",
                "ATLAS_SCREEN_MAX_METADATA_ITEMS=12",
            )
        ),
        encoding="utf-8",
    )

    config = load_config(env_file)

    assert config.screen_context_enabled is True
    assert config.screen_capture_provider == "fake"
    assert config.screen_observe_interval_ms == 750
    assert config.screen_max_frame_bytes == 4096
    assert config.screen_max_text_blocks == 7
    assert config.screen_max_metadata_items == 12


def test_default_registry_includes_masked_screen_observe_tool() -> None:
    schemas = {schema["name"]: schema for schema in build_default_registry().realtime_schemas()}

    assert "screen_observe" in schemas
    assert schemas["screen_observe"]["parameters"]["additionalProperties"] is False
