from __future__ import annotations

import json

from atlas.app.config import AtlasConfig, load_config
from atlas.app.main import build_default_registry
from atlas.tools.ui_inspect import UIInspectTool
from atlas.ui.settings import HeadlessSettingsUI, SettingsController
from atlas.vision.accessibility import (
    FakeAccessibilityProvider,
    browser_like_accessibility_elements,
    file_explorer_like_accessibility_elements,
    secret_like_accessibility_elements,
    spotify_like_accessibility_elements,
    vscode_like_accessibility_elements,
    whatsapp_like_accessibility_elements,
    youtube_web_media_like_accessibility_elements,
)
from atlas.vision.context import ScreenContextObserver, ScreenContextSettings
from atlas.vision.models import AccessibilityElement, ActiveWindowMetadata, Bounds, TextBlock
from atlas.vision.ocr import (
    FakeScreenTextProvider,
    browser_like_text_blocks,
    file_explorer_like_text_blocks,
    secret_like_text_blocks,
    spotify_like_text_blocks,
    vscode_like_text_blocks,
    whatsapp_like_text_blocks,
    youtube_web_media_like_text_blocks,
)
from atlas.vision.screen_capture import FakeScreenCaptureProvider
from atlas.vision.window_context import FakeWindowMetadataProvider


def make_config(settings_path: str) -> AtlasConfig:
    return AtlasConfig(
        openai_api_key=None,
        model="gpt-realtime-mini",
        wake_word="hey atlas",
        wake_word_provider="mock",
        wake_word_cooldown_seconds=2.0,
        wake_word_confidence_threshold=0.5,
        log_level="INFO",
        settings_path=settings_path,
    )


def make_enabled_observer(
    *,
    text_blocks: tuple[TextBlock, ...] | None = None,
    accessibility_elements: tuple[AccessibilityElement, ...] | None = None,
    settings: ScreenContextSettings | None = None,
) -> tuple[
    ScreenContextObserver,
    FakeScreenCaptureProvider,
    FakeWindowMetadataProvider,
    FakeScreenTextProvider,
    FakeAccessibilityProvider,
]:
    capture = FakeScreenCaptureProvider(width=1366, height=768)
    window = FakeWindowMetadataProvider(
        window=ActiveWindowMetadata(
            title="Atlas Fake App",
            process_name="atlas-fake.exe",
            bounds=Bounds(x=0, y=0, width=1366, height=768),
            monitor_id="monitor-1",
        )
    )
    text = FakeScreenTextProvider(
        text_blocks=(
            text_blocks
            if text_blocks is not None
            else (TextBlock("Daft Punk Get Lucky", Bounds(210, 220, 260, 24), 0.94),)
        )
    )
    accessibility = FakeAccessibilityProvider(
        accessibility_elements=(
            accessibility_elements
            if accessibility_elements is not None
            else (
                AccessibilityElement(
                    element_id="search",
                    role="edit",
                    name="Search",
                    value="",
                    bounds=Bounds(80, 96, 320, 34),
                ),
                AccessibilityElement(
                    element_id="play",
                    role="button",
                    name="Play",
                    value="",
                    bounds=Bounds(94, 610, 44, 44),
                ),
                AccessibilityElement(
                    element_id="new-chat",
                    role="button",
                    name="New chat",
                    value="",
                    bounds=Bounds(1180, 90, 94, 32),
                ),
            )
        )
    )
    observer = ScreenContextObserver(
        settings=settings or ScreenContextSettings(enabled=True),
        capture_provider=capture,
        window_provider=window,
        text_provider=text,
        accessibility_provider=accessibility,
    )
    return observer, capture, window, text, accessibility


def test_ui_inspect_disabled_or_paused_does_not_call_fake_providers() -> None:
    disabled_observer, capture, window, text, accessibility = make_enabled_observer(
        settings=ScreenContextSettings(enabled=False)
    )
    disabled = UIInspectTool(observer=disabled_observer).run({})

    assert not disabled.success
    assert disabled.error == "ATLAS_SCREEN_CONTEXT_ENABLED is false."
    assert disabled.data["inspect_attempted"] is False
    assert disabled.data["runtime_state"] == "disabled"
    assert capture.calls == 0
    assert window.calls == 0
    assert text.calls == 0
    assert accessibility.calls == 0

    paused_observer, capture, window, text, accessibility = make_enabled_observer()
    paused_observer.pause()
    paused = UIInspectTool(observer=paused_observer).run({})

    assert not paused.success
    assert paused.error == "Screen context is paused."
    assert paused.data["inspect_attempted"] is False
    assert paused.data["runtime_state"] == "paused"
    assert capture.calls == 0
    assert window.calls == 0
    assert text.calls == 0
    assert accessibility.calls == 0


def test_ui_inspect_enabled_returns_fake_scene_summary() -> None:
    observer, capture, window, text, accessibility = make_enabled_observer()
    result = UIInspectTool(observer=observer).run({})

    assert result.success
    assert result.data["runtime_state"] == "running"
    assert result.data["active_window"]["process_name"] == "atlas-fake.exe"
    assert result.data["screenshot"]["metadata"]["width"] == 1366
    assert result.data["screenshot"]["full_frame_included"] is False
    assert result.data["text_block_count"] == 1
    assert result.data["accessibility_element_count"] == 3
    assert result.data["accessibility_summary"]["roles"] == {"edit": 1, "button": 2}
    assert result.data["source_availability"]["accessibility"]["provider"] == "fake"
    assert result.data["source_availability"]["ocr"]["provider"] == "fake"
    assert result.data["privacy"]["full_screenshot_dumped"] is False
    assert result.data["privacy"]["real_desktop_mutation"] is False
    assert capture.calls == 1
    assert window.calls == 1
    assert text.calls == 1
    assert accessibility.calls == 1


def test_ui_inspect_masks_fake_uia_elements_and_ocr_text_blocks() -> None:
    observer, *_providers = make_enabled_observer(
        text_blocks=(
            TextBlock(
                "Search password=hunter2 sk-1234567890abcd",
                Bounds(40, 40, 300, 28),
                confidence=0.88,
            ),
        ),
        accessibility_elements=(
            AccessibilityElement(
                element_id="secret-field",
                role="edit",
                name="Token token=abc123456",
                value="password=hunter2",
                bounds=Bounds(20, 80, 260, 32),
                focused=True,
            ),
        ),
    )

    result = UIInspectTool(observer=observer).run({"query": "Token token=abc123456"})
    serialized = json.dumps(result.to_dict(), sort_keys=True)

    assert result.success
    assert "[REDACTED]" in serialized
    assert "hunter2" not in serialized
    assert "abc123456" not in serialized
    assert "sk-1234567890abcd" not in serialized
    assert result.data["accessibility_elements"][0]["focused"] is True
    assert result.data["candidate_search"]["target_found"] is True


def test_ui_inspect_candidate_search_exact_case_partial_and_no_match() -> None:
    observer, *_providers = make_enabled_observer()
    tool = UIInspectTool(observer=observer)

    exact = tool.run({"query": "Search", "limit": 3})
    case_insensitive = tool.run({"query": "sEaRcH", "limit": 3})
    partial = tool.run({"query": "Get Lucky", "role": "text", "limit": 3})
    no_match = tool.run({"query": "Definitely missing", "limit": 3})

    assert exact.data["candidate_search"]["target_found"] is True
    assert exact.data["candidate_search"]["ambiguous"] is False
    assert exact.data["candidate_search"]["reason"] == "target_found"
    assert exact.data["candidate_search"]["candidates"][0]["source"] == "accessibility"
    assert exact.data["candidate_search"]["candidates"][0]["role"] == "edit"
    assert exact.data["candidate_search"]["candidates"][0]["confidence"] == 0.99
    assert exact.data["candidate_search"]["candidates"][0]["enabled"] is True
    assert exact.data["candidate_search"]["candidates"][0]["focused"] is False
    assert exact.data["candidate_search"]["candidates"][0]["match_type"] == "exact"

    assert case_insensitive.data["candidate_search"]["target_found"] is True
    assert case_insensitive.data["candidate_search"]["top_confidence"] == 0.97
    assert (
        case_insensitive.data["candidate_search"]["candidates"][0]["match_type"]
        == "case_insensitive"
    )

    assert partial.data["candidate_search"]["target_found"] is True
    assert partial.data["candidate_search"]["top_confidence"] >= 0.75
    assert partial.data["candidate_search"]["candidates"][0]["source"] == "ocr"
    assert partial.data["candidate_search"]["candidates"][0]["match_type"] == "token_partial"

    assert no_match.success
    assert no_match.data["candidate_search"]["target_found"] is False
    assert no_match.data["candidate_search"]["ambiguous"] is False
    assert no_match.data["candidate_search"]["reason"] == "no_match"
    assert no_match.data["candidate_search"]["top_confidence"] == 0.0
    assert no_match.data["candidate_search"]["candidate_count"] == 0
    assert no_match.data["candidate_search"]["candidates"] == []


def test_ui_inspect_role_and_role_query_scoring_are_deterministic() -> None:
    observer, *_providers = make_enabled_observer()
    tool = UIInspectTool(observer=observer)

    role_only = tool.run({"role": "edit", "limit": 3})
    role_and_query = tool.run({"query": "Play", "role": "button", "limit": 3})

    assert role_only.data["candidate_search"]["target_found"] is True
    assert role_only.data["candidate_search"]["candidates"][0]["role"] == "edit"
    assert role_only.data["candidate_search"]["candidates"][0]["confidence"] == 0.84
    assert role_only.data["candidate_search"]["candidates"][0]["match_type"] == "role"

    assert role_and_query.data["candidate_search"]["target_found"] is True
    assert role_and_query.data["candidate_search"]["top_confidence"] == 1.0
    assert role_and_query.data["candidate_search"]["candidates"][0]["element_id"] == "play"
    assert role_and_query.data["candidate_search"]["candidates"][0]["role"] == "button"


def test_ui_inspect_ambiguity_returns_structured_candidates_without_action() -> None:
    observer, *_providers = make_enabled_observer()
    result = UIInspectTool(observer=observer).run({"role": "button", "limit": 2})
    search = result.data["candidate_search"]

    assert result.success
    assert search["target_found"] is False
    assert search["ambiguous"] is True
    assert search["reason"] == "ambiguous"
    assert search["top_confidence"] == 0.84
    assert search["candidate_count"] == 2
    assert search["returned_candidate_count"] == 2
    assert [candidate["element_id"] for candidate in search["candidates"]] == [
        "play",
        "new-chat",
    ]
    assert result.data["privacy"]["real_desktop_mutation"] is False


def test_ui_inspect_disabled_element_returns_low_confidence_payload() -> None:
    observer, *_providers = make_enabled_observer(
        text_blocks=(),
        accessibility_elements=(
            AccessibilityElement(
                element_id="disabled-search",
                role="edit",
                name="Search",
                value="",
                bounds=Bounds(80, 96, 320, 34),
                enabled=False,
            ),
        ),
    )

    result = UIInspectTool(observer=observer).run({"query": "Search", "role": "edit"})
    search = result.data["candidate_search"]

    assert result.success
    assert search["target_found"] is False
    assert search["ambiguous"] is False
    assert search["reason"] == "low_confidence"
    assert search["top_confidence"] < search["min_confidence"]
    assert search["candidate_count"] == 1
    assert search["candidates"][0]["enabled"] is False
    assert search["candidates"][0]["confidence"] < search["min_confidence"]


def test_ui_inspect_richer_fake_scene_fixtures_find_common_app_targets() -> None:
    observer, *_providers = make_enabled_observer(
        text_blocks=(
            *spotify_like_text_blocks(),
            *whatsapp_like_text_blocks(),
            *browser_like_text_blocks(),
            *file_explorer_like_text_blocks(),
            *vscode_like_text_blocks(),
            *youtube_web_media_like_text_blocks(),
            *secret_like_text_blocks(),
        ),
        accessibility_elements=(
            *spotify_like_accessibility_elements(),
            *whatsapp_like_accessibility_elements(),
            *browser_like_accessibility_elements(),
            *file_explorer_like_accessibility_elements(),
            *vscode_like_accessibility_elements(),
            *youtube_web_media_like_accessibility_elements(),
            *secret_like_accessibility_elements(),
        ),
    )
    tool = UIInspectTool(observer=observer)

    spotify_search = tool.run({"query": "Search", "role": "edit", "limit": 5})
    whatsapp_new_chat = tool.run({"query": "New chat", "role": "button", "limit": 5})
    browser_address = tool.run(
        {"query": "Address and search bar", "role": "edit", "limit": 5}
    )
    spotify_result = tool.run({"query": "Daft Punk", "role": "text", "limit": 5})
    explorer_search = tool.run({"query": "Search Downloads", "role": "edit", "limit": 5})
    vscode_terminal = tool.run({"query": "Terminal", "role": "tab", "limit": 5})
    youtube_search = tool.run({"query": "Search YouTube", "role": "edit", "limit": 5})

    assert spotify_search.data["candidate_search"]["target_found"] is True
    assert (
        spotify_search.data["candidate_search"]["candidates"][0]["element_id"]
        == "spotify-search-edit"
    )
    assert (
        spotify_search.data["candidate_search"]["candidates"][0]["provider_source"]
        == "fake.spotify"
    )

    assert whatsapp_new_chat.data["candidate_search"]["target_found"] is True
    assert (
        whatsapp_new_chat.data["candidate_search"]["candidates"][0]["element_id"]
        == "whatsapp-new-chat-button"
    )

    assert browser_address.data["candidate_search"]["target_found"] is True
    assert browser_address.data["candidate_search"]["candidates"][0]["focused"] is True
    assert (
        browser_address.data["candidate_search"]["candidates"][0]["element_id"]
        == "browser-address-search-edit"
    )

    assert spotify_result.data["candidate_search"]["target_found"] is True
    assert (
        spotify_result.data["candidate_search"]["candidates"][0]["provider_source"]
        == "fake.spotify"
    )

    assert explorer_search.data["candidate_search"]["target_found"] is True
    assert (
        explorer_search.data["candidate_search"]["candidates"][0]["element_id"]
        == "explorer-search-edit"
    )

    assert vscode_terminal.data["candidate_search"]["target_found"] is True
    assert (
        vscode_terminal.data["candidate_search"]["candidates"][0]["element_id"]
        == "vscode-terminal-tab"
    )

    assert youtube_search.data["candidate_search"]["target_found"] is True
    assert (
        youtube_search.data["candidate_search"]["candidates"][0]["element_id"]
        == "youtube-search-edit"
    )


def test_phase24_settings_save_and_load_safe_fields(tmp_path, monkeypatch) -> None:
    for key in (
        "ATLAS_UIA_ENABLED",
        "ATLAS_OCR_PROVIDER",
        "ATLAS_UIA_MAX_ELEMENTS",
        "ATLAS_UI_INSPECT_MAX_CANDIDATES",
    ):
        monkeypatch.delenv(key, raising=False)
    settings_path = tmp_path / "atlas_settings.json"
    env_file = tmp_path / ".env"
    env_file.write_text(f"ATLAS_SETTINGS_PATH={settings_path}\n", encoding="utf-8")
    ui = HeadlessSettingsUI()
    controller = SettingsController(make_config(str(settings_path)), ui=ui)

    result = controller.save(
        {
            "uia_enabled": False,
            "ocr_provider": "fake",
            "uia_max_elements": 12,
            "ui_inspect_max_candidates": 4,
        }
    )

    document = json.loads(settings_path.read_text(encoding="utf-8"))
    loaded = load_config(env_file)

    assert result.success is True
    assert result.view.uia_enabled is False
    assert result.view.ocr_provider == "fake"
    assert result.view.uia_max_elements == 12
    assert result.view.ui_inspect_max_candidates == 4
    assert document["settings"]["uia_enabled"] is False
    assert document["settings"]["ocr_provider"] == "fake"
    assert document["settings"]["uia_max_elements"] == 12
    assert document["settings"]["ui_inspect_max_candidates"] == 4
    assert "OPENAI_API_KEY" not in json.dumps(document)
    assert loaded.uia_enabled is False
    assert loaded.ocr_provider == "fake"
    assert loaded.uia_max_elements == 12
    assert loaded.ui_inspect_max_candidates == 4


def test_default_registry_includes_ui_inspect_schema() -> None:
    schemas = {schema["name"]: schema for schema in build_default_registry().realtime_schemas()}

    assert "ui_inspect" in schemas
    assert schemas["ui_inspect"]["parameters"]["additionalProperties"] is False
    assert {"query", "role", "limit"} <= set(
        schemas["ui_inspect"]["parameters"]["properties"]
    )
