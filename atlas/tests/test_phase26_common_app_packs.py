from __future__ import annotations

from atlas.agent.action_loop import RecordingFakeActionExecutor
from atlas.app.main import build_default_registry
from atlas.tools.agentic_action import AgenticActionTool
from atlas.vision.accessibility import (
    FakeAccessibilityProvider,
    browser_like_accessibility_elements,
    file_explorer_like_accessibility_elements,
    vscode_like_accessibility_elements,
    whatsapp_like_accessibility_elements,
    youtube_web_media_like_accessibility_elements,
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
    file_explorer_like_text_blocks,
    vscode_like_text_blocks,
    whatsapp_like_text_blocks,
    youtube_web_media_like_text_blocks,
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


def test_file_explorer_common_app_pack_records_fake_folder_search_open_flow() -> None:
    observer, executor = make_observer(
        title="Downloads - File Explorer",
        process_name="explorer.exe",
        text_blocks=file_explorer_like_text_blocks(),
        accessibility_elements=file_explorer_like_accessibility_elements(),
    )

    result = run_agentic_action(
        observer,
        executor,
        {
            "goal": "File Explorer'da Downloads icinde quarterly report dosyasini ara ve ac",
            "target_app": "file explorer",
            "allowed_actions": ["observe", "inspect", "type_text", "verify"],
            "verification_target": "quarterly-report.pdf",
            "app_context": {
                "folder": "Downloads",
                "file_name": "quarterly-report.pdf",
                "query": "quarterly report",
            },
        },
    )

    assert result.success
    assert result.data["request"]["target_app"] == "file_explorer"
    assert result.data["plan"]["plan_id"] == (
        "phase26.file_explorer.folder_search_open.fake.v1"
    )
    assert result.data["plan"]["app_pack"]["app_state"]["destructive_operation_allowed"] is False
    assert result.data["plan"]["app_pack"]["app_state"]["real_file_mutation"] is False
    assert result.data["plan"]["steps"][-1]["step_id"] == "verify.visible_file_openable"
    assert result.data["plan"]["steps"][-1]["candidate_search"]["candidates"][0][
        "element_id"
    ] == "explorer-file-quarterly-report"
    assert result.data["plan"]["steps"][-1]["evidence"]["real_shell_open"] is False
    assert result.data["plan"]["steps"][-1]["evidence"]["destructive_operation_allowed"] is False
    assert [record.action for record in executor.records] == [
        "observe",
        "inspect",
        "inspect",
        "type_text",
        "verify",
    ]


def test_vscode_common_app_pack_records_fake_project_file_terminal_focus_flow() -> None:
    observer, executor = make_observer(
        title="windows-sesli-asistan - Visual Studio Code",
        process_name="Code.exe",
        text_blocks=vscode_like_text_blocks(),
        accessibility_elements=vscode_like_accessibility_elements(),
    )

    result = run_agentic_action(
        observer,
        executor,
        {
            "goal": "VS Code'da projeyi bul, app_packs.py dosyasini ac ve terminale odaklan",
            "target_app": "vscode",
            "allowed_actions": ["observe", "inspect", "type_text", "verify"],
            "verification_target": "atlas/agent/app_packs.py",
            "app_context": {
                "project": "windows-sesli-asistan",
                "project_path": "workspace/windows-sesli-asistan",
                "file_name": "atlas/agent/app_packs.py",
                "terminal_name": "Terminal",
            },
        },
    )

    assert result.success
    assert result.data["plan"]["plan_id"] == "phase26.vscode.project_file_terminal.fake.v1"
    path_policy = result.data["plan"]["app_pack"]["app_state"]["workspace_path_policy"]
    assert path_policy["policy"] == "workspace_or_home_only"
    assert path_policy["allowed"] is True
    assert path_policy["real_filesystem_mutation"] is False
    assert result.data["plan"]["steps"][-1]["step_id"] == "verify.terminal_focus"
    assert result.data["plan"]["steps"][-1]["candidate_search"]["candidates"][0][
        "element_id"
    ] == "vscode-terminal-tab"
    assert result.data["plan"]["steps"][-1]["evidence"][
        "real_terminal_command_execution"
    ] is False
    assert [record.action for record in executor.records] == [
        "observe",
        "inspect",
        "inspect",
        "type_text",
        "verify",
        "verify",
    ]


def test_youtube_web_media_pack_records_fake_search_video_media_verify_flow() -> None:
    observer, executor = make_observer(
        title="Lo-fi beats for focus - YouTube - Google Chrome",
        process_name="chrome.exe",
        text_blocks=youtube_web_media_like_text_blocks(),
        accessibility_elements=youtube_web_media_like_accessibility_elements(),
    )

    result = run_agentic_action(
        observer,
        executor,
        {
            "goal": "YouTube'da lo-fi focus ara ve videoyu dogrula",
            "target_app": "youtube",
            "allowed_actions": ["observe", "inspect", "type_text", "verify"],
            "verification_target": "Lo-fi beats for focus",
            "app_context": {
                "query": "lo-fi focus",
                "video_title": "Lo-fi beats for focus",
                "media_state": "Playing",
            },
        },
    )

    assert result.success
    assert result.data["request"]["target_app"] == "web_media"
    assert result.data["plan"]["plan_id"] == "phase26.web_media.youtube_search_video.fake.v1"
    assert result.data["plan"]["app_pack"]["app_state"]["real_network_navigation"] is False
    assert result.data["plan"]["app_pack"]["app_state"]["real_media_control"] is False
    assert result.data["plan"]["steps"][1]["candidate_search"]["candidates"][0][
        "element_id"
    ] == "youtube-search-edit"
    assert result.data["plan"]["steps"][-1]["step_id"] == "verify.media_state"
    assert result.data["plan"]["steps"][-1]["evidence"]["real_media_control"] is False
    assert result.data["plan"]["steps"][-1]["evidence"]["real_network_navigation"] is False
    assert [record.action for record in executor.records] == [
        "observe",
        "inspect",
        "type_text",
        "verify",
        "verify",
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
    assert {"query", "contact", "draft_message", "folder", "file_name"} <= set(
        schema["properties"]["app_context"]["properties"]
    )
    assert {"project_path", "terminal_name", "video_title", "media_state"} <= set(
        schema["properties"]["app_context"]["properties"]
    )
