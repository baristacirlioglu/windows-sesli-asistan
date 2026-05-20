from __future__ import annotations

from atlas.agent.action_loop import RecordingFakeActionExecutor
from atlas.app.main import build_default_registry
from atlas.tools.agentic_action import AgenticActionTool
from atlas.vision.accessibility import (
    FakeAccessibilityProvider,
    browser_like_accessibility_elements,
    whatsapp_like_accessibility_elements,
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
    browser_like_text_blocks,
    whatsapp_like_text_blocks,
)
from atlas.vision.screen_capture import FakeScreenCaptureProvider
from atlas.vision.window_context import FakeWindowMetadataProvider


def make_observer(
    *,
    title: str,
    process_name: str,
    text_blocks: tuple[TextBlock, ...],
    accessibility_elements: tuple[AccessibilityElement, ...],
) -> tuple[ScreenContextObserver, RecordingFakeActionExecutor]:
    observer = ScreenContextObserver(
        settings=ScreenContextSettings(enabled=True),
        capture_provider=FakeScreenCaptureProvider(width=1366, height=768),
        window_provider=FakeWindowMetadataProvider(
            window=ActiveWindowMetadata(
                title=title,
                process_name=process_name,
                bounds=Bounds(0, 0, 1366, 768),
                monitor_id="monitor-1",
            )
        ),
        text_provider=FakeScreenTextProvider(text_blocks=text_blocks),
        accessibility_provider=FakeAccessibilityProvider(
            accessibility_elements=accessibility_elements
        ),
    )
    executor = RecordingFakeActionExecutor()
    return observer, executor


def run_agentic_action(
    observer: ScreenContextObserver,
    executor: RecordingFakeActionExecutor,
    args: dict[str, object],
) -> object:
    tool = AgenticActionTool(observer=observer, executor=executor)
    return tool.run(args)


def test_browser_common_app_pack_records_fake_search_page_flow() -> None:
    observer, executor = make_observer(
        title="Atlas docs - Google Chrome",
        process_name="chrome.exe",
        text_blocks=browser_like_text_blocks(),
        accessibility_elements=browser_like_accessibility_elements(),
    )

    result = run_agentic_action(
        observer,
        executor,
        {
            "goal": "Chrome'da Atlas docs ara",
            "target_app": "chrome",
            "allowed_actions": ["observe", "inspect", "type_text", "verify"],
            "verification_target": "Atlas docs",
            "app_context": {"query": "Atlas docs", "page_title": "Atlas docs"},
        },
    )

    assert result.success
    assert result.data["request"]["target_app"] == "browser"
    assert result.data["plan"]["plan_id"] == "phase26.browser.search_page.fake.v1"
    assert result.data["plan"]["app_pack"]["app_id"] == "browser"
    assert result.data["plan"]["app_pack"]["semantic_contract"]["fake_only"] is True
    assert result.data["plan"]["steps"][1]["candidate_search"]["candidates"][0][
        "element_id"
    ] == "browser-address-search-edit"
    assert [record.action for record in executor.records] == [
        "observe",
        "inspect",
        "type_text",
        "verify",
    ]
    assert all(item["real_desktop_mutation"] is False for item in result.data["execution_trace"])


def test_whatsapp_common_app_pack_records_fake_chat_draft_without_send() -> None:
    observer, executor = make_observer(
        title="WhatsApp",
        process_name="WhatsApp.exe",
        text_blocks=whatsapp_like_text_blocks(),
        accessibility_elements=whatsapp_like_accessibility_elements(),
    )

    result = run_agentic_action(
        observer,
        executor,
        {
            "goal": "WhatsApp'ta Ayse sohbetini bul ve taslak hazirla",
            "target_app": "whatsapp",
            "allowed_actions": ["observe", "inspect", "type_text", "verify"],
            "verification_target": "Ayse",
            "app_context": {
                "contact": "Ayse",
                "draft_message": "Toplantiya 10 dk gec kalacagim",
            },
        },
    )

    assert result.success
    assert result.data["plan"]["plan_id"] == "phase26.whatsapp.chat_draft.fake.v1"
    assert result.data["plan"]["app_pack"]["app_state"]["send_action_allowed"] is False
    assert result.data["plan"]["steps"][-1]["step_id"] == "type.draft_message"
    assert result.data["plan"]["steps"][-1]["candidate_search"]["candidates"][0][
        "element_id"
    ] == "whatsapp-message-compose-edit"
    assert result.data["plan"]["steps"][-1]["evidence"]["real_message_send"] is False
    assert [record.action for record in executor.records] == [
        "observe",
        "inspect",
        "type_text",
        "verify",
        "type_text",
    ]


def test_common_app_pack_candidate_failure_stops_before_fake_execution() -> None:
    observer, executor = make_observer(
        title="Atlas docs - Microsoft Edge",
        process_name="msedge.exe",
        text_blocks=(),
        accessibility_elements=(),
    )

    result = run_agentic_action(
        observer,
        executor,
        {
            "goal": "Edge'de Atlas docs ara",
            "target_app": "edge",
            "allowed_actions": ["observe", "inspect", "type_text", "verify"],
            "verification_target": "Atlas docs",
            "app_context": {"query": "Atlas docs"},
        },
    )

    assert not result.success
    assert result.error == "no_match"
    assert result.data["stop"]["failed_step_id"] == "find.address_search_edit"
    assert result.data["execution_trace"] == []
    assert executor.records == []


def test_default_registry_exposes_phase26_app_context_schema() -> None:
    schemas = {schema["name"]: schema for schema in build_default_registry().realtime_schemas()}
    schema = schemas["app_agentic_action"]["parameters"]

    assert "app_context" in schema["properties"]
    assert schema["properties"]["app_context"]["additionalProperties"] is False
    assert {"query", "contact", "draft_message"} <= set(
        schema["properties"]["app_context"]["properties"]
    )
