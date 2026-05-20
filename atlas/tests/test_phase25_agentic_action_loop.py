from __future__ import annotations

import json

from atlas.agent.action_loop import RecordingFakeActionExecutor
from atlas.app.main import build_default_registry
from atlas.tools.agentic_action import AgenticActionTool
from atlas.vision.accessibility import (
    FakeAccessibilityProvider,
    secret_like_accessibility_elements,
    spotify_like_accessibility_elements,
)
from atlas.vision.context import ScreenContextObserver, ScreenContextSettings
from atlas.vision.models import (
    AccessibilityElement,
    ActiveWindowMetadata,
    Bounds,
    TextBlock,
)
from atlas.vision.ocr import (
    FakeScreenTextProvider,
    secret_like_text_blocks,
    spotify_like_text_blocks,
)
from atlas.vision.screen_capture import FakeScreenCaptureProvider
from atlas.vision.window_context import FakeWindowMetadataProvider


def spotify_args(**overrides: object) -> dict[str, object]:
    args: dict[str, object] = {
        "goal": "Spotify'da Daft Punk Get Lucky ara ve cal",
        "target_app": "spotify",
        "allowed_actions": ["observe", "inspect", "type_text", "verify"],
        "max_steps": 8,
        "max_duration_seconds": 30,
        "verification_target": "Daft Punk Get Lucky",
    }
    args.update(overrides)
    return args


def make_spotify_observer(
    *,
    settings: ScreenContextSettings | None = None,
    window: ActiveWindowMetadata | None = None,
    text_blocks: tuple[TextBlock, ...] | None = None,
    accessibility_elements: tuple[AccessibilityElement, ...] | None = None,
) -> tuple[
    ScreenContextObserver,
    FakeScreenCaptureProvider,
    FakeWindowMetadataProvider,
    FakeScreenTextProvider,
    FakeAccessibilityProvider,
]:
    capture = FakeScreenCaptureProvider(width=1366, height=768)
    window_provider = FakeWindowMetadataProvider(
        window=window
        or ActiveWindowMetadata(
            title="Spotify Premium",
            process_name="spotify.exe",
            bounds=Bounds(0, 0, 1366, 768),
            monitor_id="monitor-1",
        )
    )
    text = FakeScreenTextProvider(text_blocks=text_blocks or spotify_like_text_blocks())
    accessibility = FakeAccessibilityProvider(
        accessibility_elements=accessibility_elements or spotify_like_accessibility_elements()
    )
    observer = ScreenContextObserver(
        settings=settings or ScreenContextSettings(enabled=True),
        capture_provider=capture,
        window_provider=window_provider,
        text_provider=text,
        accessibility_provider=accessibility,
    )
    return observer, capture, window_provider, text, accessibility


def run_tool(
    observer: ScreenContextObserver,
    args: dict[str, object] | None = None,
) -> tuple[object, RecordingFakeActionExecutor]:
    executor = RecordingFakeActionExecutor()
    tool = AgenticActionTool(observer=observer, executor=executor)
    return tool.run(args or spotify_args()), executor


def test_agentic_action_disabled_or_paused_never_calls_providers_or_executor() -> None:
    disabled_observer, capture, window, text, accessibility = make_spotify_observer(
        settings=ScreenContextSettings(enabled=False)
    )
    disabled, disabled_executor = run_tool(disabled_observer)

    assert not disabled.success
    assert disabled.error == "screen_context_disabled"
    assert disabled.data["status"] == "stopped"
    assert disabled.data["stop"]["reason"] == "screen_context_disabled"
    assert capture.calls == 0
    assert window.calls == 0
    assert text.calls == 0
    assert accessibility.calls == 0
    assert disabled_executor.records == []

    paused_observer, capture, window, text, accessibility = make_spotify_observer()
    paused_observer.pause()
    paused, paused_executor = run_tool(paused_observer)

    assert not paused.success
    assert paused.error == "screen_context_paused"
    assert paused.data["stop"]["reason"] == "screen_context_paused"
    assert capture.calls == 0
    assert window.calls == 0
    assert text.calls == 0
    assert accessibility.calls == 0
    assert paused_executor.records == []


def test_agentic_action_stops_on_ambiguous_ui_inspect_candidate_without_mutation() -> None:
    search_a = AccessibilityElement(
        element_id="search-a",
        role="edit",
        name="Search",
        value="",
        bounds=Bounds(80, 92, 300, 34),
    )
    search_b = AccessibilityElement(
        element_id="search-b",
        role="edit",
        name="Search",
        value="",
        bounds=Bounds(420, 92, 300, 34),
    )
    observer, *_providers = make_spotify_observer(
        accessibility_elements=(
            search_a,
            search_b,
            *spotify_like_accessibility_elements()[1:],
        )
    )

    result, executor = run_tool(observer)

    assert not result.success
    assert result.error == "ambiguous"
    assert result.data["stop"]["reason"] == "ambiguous"
    assert result.data["stop"]["failed_step_id"] == "find.search_edit"
    candidate_search = result.data["stop"]["details"]["candidate_search"]
    assert candidate_search["ambiguous"] is True
    assert candidate_search["target_found"] is False
    assert result.data["execution_trace"] == []
    assert executor.records == []
    assert result.data["real_desktop_mutation"] is False


def test_agentic_action_stops_on_low_confidence_candidate_without_mutation() -> None:
    disabled_search = AccessibilityElement(
        element_id="disabled-search",
        role="edit",
        name="Search",
        value="",
        bounds=Bounds(84, 92, 392, 38),
        enabled=False,
    )
    observer, *_providers = make_spotify_observer(
        accessibility_elements=(
            disabled_search,
            *spotify_like_accessibility_elements()[1:],
        )
    )

    result, executor = run_tool(observer)

    assert not result.success
    assert result.error == "low_confidence"
    assert result.data["stop"]["reason"] == "low_confidence"
    assert result.data["stop"]["details"]["candidate_search"]["top_confidence"] < 0.75
    assert result.data["execution_trace"] == []
    assert executor.records == []


def test_agentic_action_max_step_and_duration_guards_are_deterministic() -> None:
    step_limited_observer, *_providers = make_spotify_observer()
    step_limited, step_executor = run_tool(
        step_limited_observer,
        spotify_args(max_steps=2),
    )

    assert not step_limited.success
    assert step_limited.error == "max_steps_exceeded"
    assert step_limited.data["stop"]["failed_step_id"] == "type.query_text"
    assert [record.action for record in step_executor.records] == ["observe", "inspect"]
    assert [item["action"] for item in step_limited.data["execution_trace"]] == [
        "observe",
        "inspect",
    ]

    duration_limited_observer, *_providers = make_spotify_observer()
    duration_limited, duration_executor = run_tool(
        duration_limited_observer,
        spotify_args(max_duration_seconds=1),
    )

    assert not duration_limited.success
    assert duration_limited.error == "max_duration_exceeded"
    assert duration_limited.data["stop"]["failed_step_id"] == "find.search_edit"
    assert [record.action for record in duration_executor.records] == ["observe"]


def test_agentic_action_rejects_disallowed_actions_before_provider_calls() -> None:
    observer, capture, window, text, accessibility = make_spotify_observer()

    result, executor = run_tool(
        observer,
        spotify_args(allowed_actions=["observe", "inspect", "verify"]),
    )

    assert not result.success
    assert result.error == "disallowed_action"
    assert result.data["status"] == "rejected"
    assert result.data["stop"]["details"]["missing_required_actions"] == ["type_text"]
    assert capture.calls == 0
    assert window.calls == 0
    assert text.calls == 0
    assert accessibility.calls == 0
    assert executor.records == []


def test_agentic_action_wrong_window_and_sensitive_scene_stop_safely() -> None:
    wrong_window_observer, *_providers = make_spotify_observer(
        window=ActiveWindowMetadata(
            title="Untitled - Notepad",
            process_name="notepad.exe",
            bounds=Bounds(0, 0, 900, 700),
            monitor_id="monitor-1",
        )
    )
    wrong_window, wrong_executor = run_tool(wrong_window_observer)

    assert not wrong_window.success
    assert wrong_window.error == "wrong_window"
    assert wrong_window.data["stop"]["reason"] == "wrong_window"
    assert wrong_executor.records == []

    sensitive_observer, *_providers = make_spotify_observer(
        text_blocks=secret_like_text_blocks(),
        accessibility_elements=secret_like_accessibility_elements(),
    )
    sensitive, sensitive_executor = run_tool(sensitive_observer)
    serialized = json.dumps(sensitive.to_dict(), sort_keys=True)

    assert not sensitive.success
    assert sensitive.error == "sensitive_screen"
    assert sensitive.data["stop"]["reason"] == "sensitive_screen"
    assert sensitive_executor.records == []
    assert sensitive.data["stop"]["details"]["policy"] == "stop_on_secret_like_visible_content"
    assert "hunter2" not in serialized
    assert "abc123456" not in serialized


def test_spotify_like_fake_plan_and_execution_trace_are_deterministic() -> None:
    observer, *_providers = make_spotify_observer()

    result, executor = run_tool(observer)

    assert result.success
    assert result.data["status"] == "completed"
    assert result.data["completed"] is True
    assert result.data["fake_first"] is True
    assert result.data["real_desktop_mutation"] is False
    assert result.data["full_screenshot_included"] is False
    assert result.data["diagnostics_screenshot_dumped"] is False
    assert result.data["plan"]["plan_id"] == "phase26.spotify.search_play.fake.v1"
    assert [step["step_id"] for step in result.data["plan"]["steps"]] == [
        "observe.initial",
        "find.search_edit",
        "type.query_text",
        "find_result.play.verify",
    ]
    assert [record.action for record in executor.records] == [
        "observe",
        "inspect",
        "type_text",
        "verify",
    ]
    assert [item["action"] for item in result.data["execution_trace"]] == [
        "observe",
        "inspect",
        "type_text",
        "verify",
    ]
    assert all(item["real_desktop_mutation"] is False for item in result.data["execution_trace"])

    search_step = result.data["plan"]["steps"][1]
    type_step = result.data["plan"]["steps"][2]
    verify_step = result.data["plan"]["steps"][3]

    assert search_step["candidate_search"]["target_found"] is True
    assert search_step["candidate_search"]["candidates"][0]["element_id"] == (
        "spotify-search-edit"
    )
    assert type_step["evidence"]["input_text_preview"]["preview"] == "Daft Punk Get Lucky"
    assert type_step["evidence"]["real_keyboard_input"] is False
    assert verify_step["candidate_search"]["target_found"] is True
    assert verify_step["evidence"]["play_candidate_search"]["target_found"] is True
    assert verify_step["evidence"]["real_click"] is False
    assert verify_step["evidence"]["real_hotkey"] is False


def test_agentic_action_cancel_returns_structured_stop_without_observation() -> None:
    observer, capture, window, text, accessibility = make_spotify_observer()

    result, executor = run_tool(observer, spotify_args(cancel_requested=True))

    assert not result.success
    assert result.error == "cancelled"
    assert result.data["stop"]["reason"] == "cancelled"
    assert result.data["recovery"]["suggested_action"] == "no_recovery_user_cancelled"
    assert capture.calls == 0
    assert window.calls == 0
    assert text.calls == 0
    assert accessibility.calls == 0
    assert executor.records == []


def test_default_registry_includes_phase25_agentic_action_schema() -> None:
    schemas = {schema["name"]: schema for schema in build_default_registry().realtime_schemas()}

    assert "app_agentic_action" in schemas
    schema = schemas["app_agentic_action"]["parameters"]
    assert schema["additionalProperties"] is False
    assert {
        "goal",
        "target_app",
        "allowed_actions",
        "max_steps",
        "max_duration_seconds",
        "verification_target",
        "app_context",
    } <= set(schema["properties"])
