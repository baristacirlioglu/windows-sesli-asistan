from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from atlas.agent.models import ActionStep, TaskPlan
from atlas.safety.masking import content_preview, mask_sensitive_data, sanitize_text
from atlas.vision.element_finder import build_candidate_search_payload
from atlas.vision.models import ElementQuery, ScreenScene

APP_PACK_SCHEMA_VERSION = "atlas.agentic_app_pack.v1"
COMMON_APP_PACK_REQUIRED_ACTIONS: tuple[str, ...] = (
    "observe",
    "inspect",
    "type_text",
    "verify",
)
STRATEGY_ORDER: tuple[str, ...] = (
    "semantic_tool",
    "app_adapter",
    "uia",
    "ocr_vision",
    "coordinate",
)


@dataclass(frozen=True)
class CommonAppPack:
    app_id: str
    pack_id: str
    display_name: str
    aliases: tuple[str, ...]
    window_aliases: tuple[str, ...]
    required_actions: tuple[str, ...] = COMMON_APP_PACK_REQUIRED_ACTIONS

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "schema_version": APP_PACK_SCHEMA_VERSION,
            "app_id": sanitize_text(self.app_id),
            "pack_id": sanitize_text(self.pack_id),
            "display_name": sanitize_text(self.display_name),
            "aliases": [sanitize_text(alias) for alias in self.aliases],
            "window_aliases": [sanitize_text(alias) for alias in self.window_aliases],
            "required_actions": [sanitize_text(action) for action in self.required_actions],
        }


SPOTIFY_PACK = CommonAppPack(
    app_id="spotify",
    pack_id="phase26.spotify.search_play.fake.v1",
    display_name="Spotify",
    aliases=("spotify", "spotify.exe", "spotify desktop"),
    window_aliases=("spotify",),
)
BROWSER_PACK = CommonAppPack(
    app_id="browser",
    pack_id="phase26.browser.search_page.fake.v1",
    display_name="Chrome/Edge browser",
    aliases=(
        "browser",
        "chrome",
        "chrome.exe",
        "google chrome",
        "edge",
        "edge.exe",
        "msedge",
        "msedge.exe",
        "microsoft edge",
    ),
    window_aliases=("chrome", "msedge", "edge", "browser"),
)
WHATSAPP_PACK = CommonAppPack(
    app_id="whatsapp",
    pack_id="phase26.whatsapp.chat_draft.fake.v1",
    display_name="WhatsApp",
    aliases=("whatsapp", "whatsapp.exe", "whatsapp desktop"),
    window_aliases=("whatsapp",),
)
FILE_EXPLORER_PACK = CommonAppPack(
    app_id="file_explorer",
    pack_id="phase26.file_explorer.folder_search_open.fake.v1",
    display_name="File Explorer",
    aliases=(
        "file explorer",
        "explorer",
        "explorer.exe",
        "windows explorer",
        "files",
        "dosya gezgini",
    ),
    window_aliases=("explorer", "file explorer", "dosya gezgini"),
)
VSCODE_PACK = CommonAppPack(
    app_id="vscode",
    pack_id="phase26.vscode.project_file_terminal.fake.v1",
    display_name="VS Code",
    aliases=(
        "vscode",
        "vs code",
        "code",
        "code.exe",
        "visual studio code",
    ),
    window_aliases=("code", "visual studio code", "vscode"),
)
WEB_MEDIA_PACK = CommonAppPack(
    app_id="web_media",
    pack_id="phase26.web_media.youtube_search_video.fake.v1",
    display_name="YouTube/web media",
    aliases=(
        "youtube",
        "you tube",
        "web media",
        "web_media",
        "media",
        "video",
        "youtube.com",
    ),
    window_aliases=("youtube", "chrome", "msedge", "edge", "browser"),
)

COMMON_APP_PACKS: tuple[CommonAppPack, ...] = (
    SPOTIFY_PACK,
    BROWSER_PACK,
    WHATSAPP_PACK,
    FILE_EXPLORER_PACK,
    VSCODE_PACK,
    WEB_MEDIA_PACK,
)


def common_app_pack_ids() -> tuple[str, ...]:
    return tuple(pack.app_id for pack in COMMON_APP_PACKS)


def get_common_app_pack(target_app: str) -> CommonAppPack | None:
    normalized = _normalize(target_app)
    for pack in COMMON_APP_PACKS:
        if normalized == pack.app_id or normalized in {_normalize(alias) for alias in pack.aliases}:
            return pack
    return None


def infer_common_app_target(*, goal: str, target_app: str) -> str:
    requested = _normalize(target_app)
    if requested:
        pack = get_common_app_pack(requested)
        return pack.app_id if pack else requested

    normalized_goal = f" {_normalize(goal).replace('.', ' ')} "
    for pack in COMMON_APP_PACKS:
        if any(
            f" {_normalize(alias).replace('.exe', '')} " in normalized_goal
            for alias in pack.aliases
        ):
            return pack.app_id
    return requested


def app_pack_window_matches(scene: ScreenScene, pack: CommonAppPack) -> bool:
    if scene.active_window is None:
        return False
    haystack = (
        f"{scene.active_window.process_name} {scene.active_window.title}"
        .casefold()
        .replace(".exe", "")
    )
    return any(alias in haystack for alias in pack.window_aliases)


def safe_app_context(value: Mapping[str, Any] | None) -> dict[str, Any]:
    if value is None:
        return {}

    safe: dict[str, Any] = {}
    for key in (
        "query",
        "track",
        "song",
        "page_title",
        "contact",
        "chat",
        "draft_message",
        "summary_target",
        "folder",
        "common_folder",
        "file_name",
        "project",
        "project_path",
        "workspace_root",
        "terminal",
        "terminal_name",
        "video_title",
        "media_title",
        "media_state",
    ):
        max_length = 500 if key == "draft_message" else 240
        text = _optional_text(value.get(key), max_length=max_length)
        if not text:
            continue
        if key == "draft_message":
            safe[key] = content_preview(text, limit=120)
        else:
            safe[key] = sanitize_text(text)
    return mask_sensitive_data(safe)


def derive_pack_verification_target(
    *,
    pack: CommonAppPack | None,
    goal: str,
    app_context: Mapping[str, Any] | None,
) -> str:
    if pack is None:
        return _optional_text(goal, max_length=240)
    if pack.app_id == "spotify":
        return _first_context_text(app_context, ("track", "song", "query")) or _strip_goal_terms(
            goal,
            ("spotify", "ara", "cal", "play", "oynat", "sarki"),
        )
    if pack.app_id == "browser":
        return _first_context_text(app_context, ("page_title", "query")) or _strip_goal_terms(
            goal,
            ("chrome", "edge", "browser", "krom", "ara", "search", "open"),
        )
    if pack.app_id == "whatsapp":
        return _first_context_text(app_context, ("contact", "chat", "summary_target")) or (
            _strip_goal_terms(
                goal,
                ("whatsapp", "sohbet", "chat", "ara", "taslak", "mesaj", "draft"),
            )
        )
    if pack.app_id == "file_explorer":
        return _first_context_text(
            app_context,
            ("file_name", "query", "folder", "common_folder"),
        ) or _strip_goal_terms(
            goal,
            (
                "file explorer",
                "explorer",
                "dosya gezgini",
                "dosya",
                "klasor",
                "klasör",
                "ara",
                "ac",
                "aç",
                "open",
                "search",
            ),
        )
    if pack.app_id == "vscode":
        return _first_context_text(
            app_context,
            ("file_name", "project", "project_path", "workspace_root", "terminal_name", "terminal"),
        ) or _strip_goal_terms(
            goal,
            (
                "vscode",
                "vs code",
                "visual studio code",
                "code",
                "proje",
                "project",
                "dosya",
                "file",
                "terminal",
                "focus",
                "odakla",
                "ac",
                "aç",
            ),
        )
    if pack.app_id == "web_media":
        return _first_context_text(
            app_context,
            ("video_title", "media_title", "page_title", "query"),
        ) or _strip_goal_terms(
            goal,
            (
                "youtube",
                "you tube",
                "web media",
                "video",
                "media",
                "ara",
                "search",
                "play",
                "oynat",
                "ac",
                "aç",
            ),
        )
    return _optional_text(goal, max_length=240)


def build_common_app_pack_plan(
    *,
    pack: CommonAppPack,
    goal: str,
    allowed_actions: tuple[str, ...],
    max_steps: int,
    max_duration_seconds: float,
    verification_target: str,
    app_context: Mapping[str, Any] | None,
    scene: ScreenScene,
    max_candidates: int,
) -> TaskPlan:
    if pack.app_id == "spotify":
        return _build_spotify_search_play_plan(
            pack=pack,
            goal=goal,
            allowed_actions=allowed_actions,
            max_steps=max_steps,
            max_duration_seconds=max_duration_seconds,
            verification_target=verification_target,
            app_context=app_context,
            scene=scene,
            max_candidates=max_candidates,
        )
    if pack.app_id == "browser":
        return _build_browser_search_page_plan(
            pack=pack,
            goal=goal,
            allowed_actions=allowed_actions,
            max_steps=max_steps,
            max_duration_seconds=max_duration_seconds,
            verification_target=verification_target,
            app_context=app_context,
            scene=scene,
            max_candidates=max_candidates,
        )
    if pack.app_id == "whatsapp":
        return _build_whatsapp_chat_draft_plan(
            pack=pack,
            goal=goal,
            allowed_actions=allowed_actions,
            max_steps=max_steps,
            max_duration_seconds=max_duration_seconds,
            verification_target=verification_target,
            app_context=app_context,
            scene=scene,
            max_candidates=max_candidates,
        )
    if pack.app_id == "file_explorer":
        return _build_file_explorer_folder_search_open_plan(
            pack=pack,
            goal=goal,
            allowed_actions=allowed_actions,
            max_steps=max_steps,
            max_duration_seconds=max_duration_seconds,
            verification_target=verification_target,
            app_context=app_context,
            scene=scene,
            max_candidates=max_candidates,
        )
    if pack.app_id == "vscode":
        return _build_vscode_project_file_terminal_plan(
            pack=pack,
            goal=goal,
            allowed_actions=allowed_actions,
            max_steps=max_steps,
            max_duration_seconds=max_duration_seconds,
            verification_target=verification_target,
            app_context=app_context,
            scene=scene,
            max_candidates=max_candidates,
        )
    if pack.app_id == "web_media":
        return _build_web_media_search_video_plan(
            pack=pack,
            goal=goal,
            allowed_actions=allowed_actions,
            max_steps=max_steps,
            max_duration_seconds=max_duration_seconds,
            verification_target=verification_target,
            app_context=app_context,
            scene=scene,
            max_candidates=max_candidates,
        )
    raise ValueError(f"Unsupported common app pack: {pack.app_id}")


def _build_spotify_search_play_plan(
    *,
    pack: CommonAppPack,
    goal: str,
    allowed_actions: tuple[str, ...],
    max_steps: int,
    max_duration_seconds: float,
    verification_target: str,
    app_context: Mapping[str, Any] | None,
    scene: ScreenScene,
    max_candidates: int,
) -> TaskPlan:
    search_candidate = _candidate(scene, query="Search", role="edit", max_candidates=max_candidates)
    result_candidate = _candidate(
        scene,
        query=verification_target,
        role="text",
        max_candidates=max_candidates,
    )
    play_candidate = _candidate(scene, query="Play", role="button", max_candidates=max_candidates)
    search_strategy = _selected_strategy(search_candidate)
    result_strategy = _selected_strategy(result_candidate)
    steps = (
        ActionStep(
            step_id="observe.initial",
            action="observe",
            strategy="screen_context",
            description="Observe the active window and safe screen scene metadata.",
            expected_outcome="Spotify-like window scene is available.",
            decision_order=_decision_order("screen_context"),
        ),
        ActionStep(
            step_id="find.search_edit",
            action="inspect",
            strategy=search_strategy,
            description="Find the Spotify-like search edit control.",
            target_query="Search",
            target_role="edit",
            expected_outcome="A confident search edit candidate is selected.",
            candidate_search=search_candidate,
            decision_order=_decision_order(search_strategy),
        ),
        ActionStep(
            step_id="type.query_text",
            action="type_text",
            strategy=search_strategy,
            description="Record a fake type-text action bound to the search edit candidate.",
            target_query="Search",
            target_role="edit",
            expected_outcome="The verification target would be typed into the search field.",
            candidate_search=search_candidate,
            evidence={
                "input_text_preview": content_preview(verification_target, limit=96),
                "fake_action_only": True,
                "real_keyboard_input": False,
            },
            decision_order=_decision_order(search_strategy),
        ),
        ActionStep(
            step_id="find_result.play.verify",
            action="verify",
            strategy=result_strategy,
            description="Find the expected result/play affordance and verify fake playback intent.",
            target_query=verification_target,
            target_role="text",
            expected_outcome="Result and play evidence are present in the fake scene.",
            candidate_search=result_candidate,
            evidence={
                "play_candidate_search": play_candidate,
                "fake_playback_only": True,
                "real_click": False,
                "real_hotkey": False,
            },
            decision_order=_decision_order(result_strategy),
        ),
    )
    return _task_plan(
        pack=pack,
        goal=goal,
        allowed_actions=allowed_actions,
        max_steps=max_steps,
        max_duration_seconds=max_duration_seconds,
        verification_target=verification_target,
        app_context=app_context,
        app_state={
            "flow": "search_play",
            "query_preview": content_preview(verification_target, limit=120),
            "playback_verify_required": True,
        },
        steps=steps,
    )


def _build_browser_search_page_plan(
    *,
    pack: CommonAppPack,
    goal: str,
    allowed_actions: tuple[str, ...],
    max_steps: int,
    max_duration_seconds: float,
    verification_target: str,
    app_context: Mapping[str, Any] | None,
    scene: ScreenScene,
    max_candidates: int,
) -> TaskPlan:
    query_text = _first_context_text(app_context, ("query", "page_title")) or verification_target
    page_text = _first_context_text(app_context, ("page_title",)) or verification_target
    address_candidate = _candidate(
        scene,
        query="Address and search bar",
        role="edit",
        max_candidates=max_candidates,
    )
    page_candidate = _candidate(
        scene,
        query=page_text,
        role="",
        max_candidates=max_candidates,
    )
    address_strategy = _selected_strategy(address_candidate)
    page_strategy = _selected_strategy(page_candidate)
    steps = (
        ActionStep(
            step_id="observe.initial",
            action="observe",
            strategy="screen_context",
            description="Observe the active browser window and safe scene metadata.",
            expected_outcome="Browser-like window scene is available.",
            decision_order=_decision_order("screen_context"),
        ),
        ActionStep(
            step_id="find.address_search_edit",
            action="inspect",
            strategy=address_strategy,
            description="Find the browser address/search edit control.",
            target_query="Address and search bar",
            target_role="edit",
            expected_outcome="A confident browser search candidate is selected.",
            candidate_search=address_candidate,
            decision_order=_decision_order(address_strategy),
        ),
        ActionStep(
            step_id="type.browser_query",
            action="type_text",
            strategy=address_strategy,
            description="Record a fake browser query entry bound to the address/search bar.",
            target_query="Address and search bar",
            target_role="edit",
            expected_outcome="The browser query would be typed without real keyboard input.",
            candidate_search=address_candidate,
            evidence={
                "query_preview": content_preview(query_text, limit=120),
                "fake_navigation_only": True,
                "real_keyboard_input": False,
                "real_network_navigation": False,
            },
            decision_order=_decision_order(address_strategy),
        ),
        ActionStep(
            step_id="verify.browser_page",
            action="verify",
            strategy=page_strategy,
            description=(
                "Verify the expected browser tab or page text is visible in the fake scene."
            ),
            target_query=page_text,
            expected_outcome="Expected browser page evidence is visible.",
            candidate_search=page_candidate,
            evidence={
                "page_verify_preview": content_preview(page_text, limit=120),
                "real_network_navigation": False,
            },
            decision_order=_decision_order(page_strategy),
        ),
    )
    return _task_plan(
        pack=pack,
        goal=goal,
        allowed_actions=allowed_actions,
        max_steps=max_steps,
        max_duration_seconds=max_duration_seconds,
        verification_target=verification_target,
        app_context=app_context,
        app_state={
            "flow": "search_page",
            "query_preview": content_preview(query_text, limit=120),
            "page_verify_preview": content_preview(page_text, limit=120),
        },
        steps=steps,
    )


def _build_whatsapp_chat_draft_plan(
    *,
    pack: CommonAppPack,
    goal: str,
    allowed_actions: tuple[str, ...],
    max_steps: int,
    max_duration_seconds: float,
    verification_target: str,
    app_context: Mapping[str, Any] | None,
    scene: ScreenScene,
    max_candidates: int,
) -> TaskPlan:
    contact = _first_context_text(app_context, ("contact", "chat", "summary_target"))
    contact = contact or verification_target
    draft_message = _first_context_text(app_context, ("draft_message",))
    search_candidate = _candidate(
        scene,
        query="Search or start new chat",
        role="edit",
        max_candidates=max_candidates,
    )
    chat_candidate = _candidate(scene, query=contact, role="text", max_candidates=max_candidates)
    search_strategy = _selected_strategy(search_candidate)
    chat_strategy = _selected_strategy(chat_candidate)
    steps: list[ActionStep] = [
        ActionStep(
            step_id="observe.initial",
            action="observe",
            strategy="screen_context",
            description="Observe the active WhatsApp window and safe scene metadata.",
            expected_outcome="WhatsApp-like window scene is available.",
            decision_order=_decision_order("screen_context"),
        ),
        ActionStep(
            step_id="find.chat_search_edit",
            action="inspect",
            strategy=search_strategy,
            description="Find the WhatsApp-like chat search edit control.",
            target_query="Search or start new chat",
            target_role="edit",
            expected_outcome="A confident chat search candidate is selected.",
            candidate_search=search_candidate,
            decision_order=_decision_order(search_strategy),
        ),
        ActionStep(
            step_id="type.contact_query",
            action="type_text",
            strategy=search_strategy,
            description="Record a fake chat search query for the requested contact.",
            target_query="Search or start new chat",
            target_role="edit",
            expected_outcome="The contact query would be typed without real keyboard input.",
            candidate_search=search_candidate,
            evidence={
                "contact_preview": content_preview(contact, limit=96),
                "fake_action_only": True,
                "real_keyboard_input": False,
            },
            decision_order=_decision_order(search_strategy),
        ),
        ActionStep(
            step_id="verify.chat_visible",
            action="verify",
            strategy=chat_strategy,
            description="Verify the requested chat is visible before drafting or summarizing.",
            target_query=contact,
            target_role="text",
            expected_outcome="Requested chat evidence is visible in the fake scene.",
            candidate_search=chat_candidate,
            evidence={
                "read_visible_summary_only": not bool(draft_message),
                "real_message_send": False,
            },
            decision_order=_decision_order(chat_strategy),
        ),
    ]

    if draft_message:
        compose_candidate = _candidate(
            scene,
            query="Type a message",
            role="edit",
            max_candidates=max_candidates,
        )
        compose_strategy = _selected_strategy(compose_candidate)
        steps.append(
            ActionStep(
                step_id="type.draft_message",
                action="type_text",
                strategy=compose_strategy,
                description="Record a fake WhatsApp draft without sending a message.",
                target_query="Type a message",
                target_role="edit",
                expected_outcome="A message draft would be prepared without send action.",
                candidate_search=compose_candidate,
                evidence={
                    "draft_message_preview": content_preview(draft_message, limit=120),
                    "fake_draft_only": True,
                    "real_keyboard_input": False,
                    "real_message_send": False,
                },
                decision_order=_decision_order(compose_strategy),
            )
        )

    return _task_plan(
        pack=pack,
        goal=goal,
        allowed_actions=allowed_actions,
        max_steps=max_steps,
        max_duration_seconds=max_duration_seconds,
        verification_target=verification_target,
        app_context=app_context,
        app_state={
            "flow": "chat_draft" if draft_message else "chat_visible_summary",
            "contact_preview": content_preview(contact, limit=96),
            "draft_message_preview": content_preview(draft_message, limit=120)
            if draft_message
            else None,
            "send_action_allowed": False,
        },
        steps=tuple(steps),
    )


def _build_file_explorer_folder_search_open_plan(
    *,
    pack: CommonAppPack,
    goal: str,
    allowed_actions: tuple[str, ...],
    max_steps: int,
    max_duration_seconds: float,
    verification_target: str,
    app_context: Mapping[str, Any] | None,
    scene: ScreenScene,
    max_candidates: int,
) -> TaskPlan:
    folder = _first_context_text(app_context, ("folder", "common_folder")) or "Downloads"
    file_query = _first_context_text(app_context, ("file_name", "query")) or verification_target
    search_label = f"Search {folder}" if folder else "Search"
    folder_candidate = _candidate(
        scene,
        query=folder,
        role="text",
        max_candidates=max_candidates,
    )
    search_candidate = _candidate(
        scene,
        query=search_label,
        role="edit",
        max_candidates=max_candidates,
    )
    file_candidate = _candidate(
        scene,
        query=file_query,
        role="text",
        max_candidates=max_candidates,
    )
    open_candidate = _candidate(scene, query="Open", role="button", max_candidates=max_candidates)
    folder_strategy = _selected_strategy(folder_candidate)
    search_strategy = _selected_strategy(search_candidate)
    file_strategy = _selected_strategy(file_candidate)
    steps = (
        ActionStep(
            step_id="observe.initial",
            action="observe",
            strategy="screen_context",
            description="Observe the active File Explorer window and safe scene metadata.",
            expected_outcome="File Explorer-like window scene is available.",
            decision_order=_decision_order("screen_context"),
        ),
        ActionStep(
            step_id="find.common_folder",
            action="inspect",
            strategy=folder_strategy,
            description="Find the visible common folder context before searching.",
            target_query=folder,
            target_role="text",
            expected_outcome="The requested common folder is visible in the fake scene.",
            candidate_search=folder_candidate,
            decision_order=_decision_order(folder_strategy),
        ),
        ActionStep(
            step_id="find.file_search_edit",
            action="inspect",
            strategy=search_strategy,
            description="Find the File Explorer search edit control.",
            target_query=search_label,
            target_role="edit",
            expected_outcome="A confident folder search candidate is selected.",
            candidate_search=search_candidate,
            decision_order=_decision_order(search_strategy),
        ),
        ActionStep(
            step_id="type.file_query",
            action="type_text",
            strategy=search_strategy,
            description="Record a fake file search query without real keyboard input.",
            target_query=search_label,
            target_role="edit",
            expected_outcome="The file query would be typed into File Explorer search.",
            candidate_search=search_candidate,
            evidence={
                "file_query_preview": content_preview(file_query, limit=120),
                "fake_action_only": True,
                "real_keyboard_input": False,
                "real_filesystem_mutation": False,
            },
            decision_order=_decision_order(search_strategy),
        ),
        ActionStep(
            step_id="verify.visible_file_openable",
            action="verify",
            strategy=file_strategy,
            description="Verify the visible file item and model an open-file intent safely.",
            target_query=file_query,
            target_role="text",
            expected_outcome="The visible file can be selected for a fake open action.",
            candidate_search=file_candidate,
            evidence={
                "open_candidate_search": open_candidate,
                "fake_open_visible_file_only": True,
                "real_shell_open": False,
                "real_file_mutation": False,
                "destructive_operation_allowed": False,
            },
            decision_order=_decision_order(file_strategy),
        ),
    )
    return _task_plan(
        pack=pack,
        goal=goal,
        allowed_actions=allowed_actions,
        max_steps=max_steps,
        max_duration_seconds=max_duration_seconds,
        verification_target=verification_target,
        app_context=app_context,
        app_state={
            "flow": "folder_search_open_visible_file",
            "folder_preview": content_preview(folder, limit=96),
            "file_query_preview": content_preview(file_query, limit=120),
            "destructive_operation_allowed": False,
            "delete_move_rename_allowed": False,
            "real_file_mutation": False,
            "real_shell_open": False,
        },
        steps=steps,
    )


def _build_vscode_project_file_terminal_plan(
    *,
    pack: CommonAppPack,
    goal: str,
    allowed_actions: tuple[str, ...],
    max_steps: int,
    max_duration_seconds: float,
    verification_target: str,
    app_context: Mapping[str, Any] | None,
    scene: ScreenScene,
    max_candidates: int,
) -> TaskPlan:
    project = _first_context_text(app_context, ("project", "workspace_root")) or (
        "windows-sesli-asistan"
    )
    file_name = _first_context_text(app_context, ("file_name", "query")) or verification_target
    terminal = _first_context_text(app_context, ("terminal_name", "terminal")) or "Terminal"
    path_policy = _workspace_home_path_policy_state(
        _first_context_text(app_context, ("project_path", "workspace_root"))
    )
    project_candidate = _candidate(
        scene,
        query=project,
        role="text",
        max_candidates=max_candidates,
    )
    quick_open_candidate = _candidate(
        scene,
        query="Go to File",
        role="edit",
        max_candidates=max_candidates,
    )
    file_candidate = _candidate(scene, query=file_name, role="", max_candidates=max_candidates)
    terminal_candidate = _candidate(
        scene,
        query=terminal,
        role="tab",
        max_candidates=max_candidates,
    )
    project_strategy = _selected_strategy(project_candidate)
    quick_open_strategy = _selected_strategy(quick_open_candidate)
    file_strategy = _selected_strategy(file_candidate)
    terminal_strategy = _selected_strategy(terminal_candidate)
    steps = (
        ActionStep(
            step_id="observe.initial",
            action="observe",
            strategy="screen_context",
            description="Observe the active VS Code window and safe scene metadata.",
            expected_outcome="VS Code-like window scene is available.",
            decision_order=_decision_order("screen_context"),
        ),
        ActionStep(
            step_id="find.project_context",
            action="inspect",
            strategy=project_strategy,
            description="Verify the visible workspace/project context.",
            target_query=project,
            target_role="text",
            expected_outcome="The requested project or workspace is visible.",
            candidate_search=project_candidate,
            evidence={"workspace_path_policy": path_policy},
            decision_order=_decision_order(project_strategy),
        ),
        ActionStep(
            step_id="find.quick_open_edit",
            action="inspect",
            strategy=quick_open_strategy,
            description="Find the VS Code quick-open/file search edit control.",
            target_query="Go to File",
            target_role="edit",
            expected_outcome="A confident quick-open candidate is selected.",
            candidate_search=quick_open_candidate,
            decision_order=_decision_order(quick_open_strategy),
        ),
        ActionStep(
            step_id="type.file_query",
            action="type_text",
            strategy=quick_open_strategy,
            description="Record a fake quick-open file query.",
            target_query="Go to File",
            target_role="edit",
            expected_outcome="The file name would be typed into quick open.",
            candidate_search=quick_open_candidate,
            evidence={
                "file_query_preview": content_preview(file_name, limit=120),
                "fake_action_only": True,
                "real_keyboard_input": False,
                "real_filesystem_mutation": False,
            },
            decision_order=_decision_order(quick_open_strategy),
        ),
        ActionStep(
            step_id="verify.file_visible",
            action="verify",
            strategy=file_strategy,
            description="Verify the requested file is visible/open in the fake editor state.",
            target_query=file_name,
            expected_outcome="Requested file evidence is visible.",
            candidate_search=file_candidate,
            evidence={
                "fake_file_focus_only": True,
                "real_file_open": False,
                "real_filesystem_mutation": False,
            },
            decision_order=_decision_order(file_strategy),
        ),
        ActionStep(
            step_id="verify.terminal_focus",
            action="verify",
            strategy=terminal_strategy,
            description="Verify the terminal panel can be focused in fake state.",
            target_query=terminal,
            target_role="tab",
            expected_outcome="Terminal focus evidence is visible.",
            candidate_search=terminal_candidate,
            evidence={
                "fake_terminal_focus_only": True,
                "real_terminal_command_execution": False,
                "real_keyboard_input": False,
            },
            decision_order=_decision_order(terminal_strategy),
        ),
    )
    return _task_plan(
        pack=pack,
        goal=goal,
        allowed_actions=allowed_actions,
        max_steps=max_steps,
        max_duration_seconds=max_duration_seconds,
        verification_target=verification_target,
        app_context=app_context,
        app_state={
            "flow": "project_file_terminal_focus",
            "project_preview": content_preview(project, limit=96),
            "file_query_preview": content_preview(file_name, limit=120),
            "terminal_preview": content_preview(terminal, limit=96),
            "workspace_path_policy": path_policy,
            "real_terminal_command_execution": False,
            "real_filesystem_mutation": False,
        },
        steps=steps,
    )


def _build_web_media_search_video_plan(
    *,
    pack: CommonAppPack,
    goal: str,
    allowed_actions: tuple[str, ...],
    max_steps: int,
    max_duration_seconds: float,
    verification_target: str,
    app_context: Mapping[str, Any] | None,
    scene: ScreenScene,
    max_candidates: int,
) -> TaskPlan:
    query_text = _first_context_text(app_context, ("query", "video_title", "media_title")) or (
        verification_target
    )
    video_title = _first_context_text(
        app_context,
        ("video_title", "media_title", "page_title"),
    ) or verification_target
    media_state = _first_context_text(app_context, ("media_state",)) or "Playing"
    search_candidate = _candidate(
        scene,
        query="Search YouTube",
        role="edit",
        max_candidates=max_candidates,
    )
    video_candidate = _candidate(
        scene,
        query=video_title,
        role="text",
        max_candidates=max_candidates,
    )
    media_candidate = _candidate(
        scene,
        query=media_state,
        role="text",
        max_candidates=max_candidates,
    )
    control_candidate = _candidate(
        scene,
        query="Pause",
        role="button",
        max_candidates=max_candidates,
    )
    search_strategy = _selected_strategy(search_candidate)
    video_strategy = _selected_strategy(video_candidate)
    media_strategy = _selected_strategy(media_candidate)
    steps = (
        ActionStep(
            step_id="observe.initial",
            action="observe",
            strategy="screen_context",
            description="Observe the active YouTube/web media browser window.",
            expected_outcome="YouTube/web media-like scene is available.",
            decision_order=_decision_order("screen_context"),
        ),
        ActionStep(
            step_id="find.media_search_edit",
            action="inspect",
            strategy=search_strategy,
            description="Find the web media search edit control.",
            target_query="Search YouTube",
            target_role="edit",
            expected_outcome="A confident media search candidate is selected.",
            candidate_search=search_candidate,
            decision_order=_decision_order(search_strategy),
        ),
        ActionStep(
            step_id="type.media_query",
            action="type_text",
            strategy=search_strategy,
            description="Record a fake YouTube/web media search query.",
            target_query="Search YouTube",
            target_role="edit",
            expected_outcome="The media query would be typed without real navigation.",
            candidate_search=search_candidate,
            evidence={
                "query_preview": content_preview(query_text, limit=120),
                "fake_navigation_only": True,
                "real_keyboard_input": False,
                "real_network_navigation": False,
            },
            decision_order=_decision_order(search_strategy),
        ),
        ActionStep(
            step_id="verify.video_page",
            action="verify",
            strategy=video_strategy,
            description="Verify the expected video/page title is visible in the fake scene.",
            target_query=video_title,
            target_role="text",
            expected_outcome="Expected video/page evidence is visible.",
            candidate_search=video_candidate,
            evidence={
                "video_title_preview": content_preview(video_title, limit=120),
                "real_network_navigation": False,
            },
            decision_order=_decision_order(video_strategy),
        ),
        ActionStep(
            step_id="verify.media_state",
            action="verify",
            strategy=media_strategy,
            description="Verify media playback state/control evidence without controlling browser.",
            target_query=media_state,
            target_role="text",
            expected_outcome="Media state evidence is visible.",
            candidate_search=media_candidate,
            evidence={
                "control_candidate_search": control_candidate,
                "fake_media_verify_only": True,
                "real_media_control": False,
                "real_network_navigation": False,
            },
            decision_order=_decision_order(media_strategy),
        ),
    )
    return _task_plan(
        pack=pack,
        goal=goal,
        allowed_actions=allowed_actions,
        max_steps=max_steps,
        max_duration_seconds=max_duration_seconds,
        verification_target=verification_target,
        app_context=app_context,
        app_state={
            "flow": "youtube_web_media_search_video",
            "query_preview": content_preview(query_text, limit=120),
            "video_title_preview": content_preview(video_title, limit=120),
            "media_state_preview": content_preview(media_state, limit=96),
            "real_network_navigation": False,
            "real_media_control": False,
        },
        steps=steps,
    )


def _task_plan(
    *,
    pack: CommonAppPack,
    goal: str,
    allowed_actions: tuple[str, ...],
    max_steps: int,
    max_duration_seconds: float,
    verification_target: str,
    app_context: Mapping[str, Any] | None,
    app_state: dict[str, Any],
    steps: tuple[ActionStep, ...],
) -> TaskPlan:
    return TaskPlan(
        plan_id=pack.pack_id,
        goal=goal,
        target_app=pack.app_id,
        allowed_actions=allowed_actions,
        max_steps=max_steps,
        max_duration_seconds=max_duration_seconds,
        verification_target=verification_target,
        steps=steps,
        strategy_order=STRATEGY_ORDER,
        app_pack={
            **pack.to_safe_dict(),
            "context": safe_app_context(app_context),
            "app_state": mask_sensitive_data(app_state),
            "semantic_contract": {
                "available": True,
                "fake_only": True,
                "real_app_mutation": False,
            },
            "vision_fallback_contract": {
                "available": True,
                "sources": ["accessibility", "ocr"],
                "coordinate_fallback_modelled": True,
                "real_coordinate_action": False,
            },
        },
    )


def _candidate(
    scene: ScreenScene,
    *,
    query: str,
    role: str,
    max_candidates: int,
) -> dict[str, Any]:
    return build_candidate_search_payload(
        scene=scene,
        element_query=ElementQuery(query=query, role=role, limit=max_candidates),
        max_candidates=max_candidates,
    )


def _selected_strategy(candidate_search: dict[str, Any]) -> str:
    candidates = candidate_search.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return "none"
    source = str(candidates[0].get("source", "")).casefold()
    if source == "accessibility":
        return "uia"
    if source in {"ocr", "text"}:
        return "ocr_vision"
    return "coordinate"


def _decision_order(selected_strategy: str) -> tuple[dict[str, Any], ...]:
    return tuple(
        {
            "layer": strategy,
            "selected": strategy == selected_strategy,
            "available": strategy in {"app_adapter", "uia", "ocr_vision", "coordinate"},
            "reason": _strategy_reason(strategy, selected_strategy),
        }
        for strategy in STRATEGY_ORDER
    )


def _strategy_reason(strategy: str, selected_strategy: str) -> str:
    if strategy == selected_strategy:
        return "selected_for_phase26_fake_pack"
    if strategy == "semantic_tool":
        return "direct_tool_not_required_for_fake_pack"
    if strategy == "app_adapter":
        return "phase26_common_app_pack_contract_available"
    if strategy == "coordinate":
        return "fallback_modelled_but_not_used"
    return "not_selected"


def _workspace_home_path_policy_state(requested_path: str) -> dict[str, Any]:
    requested = _optional_text(requested_path, max_length=240)
    if not requested:
        return {
            "policy": "workspace_or_home_only",
            "requested_path_preview": None,
            "allowed": True,
            "reason": "using_visible_workspace_fixture",
            "path_exists_checked": False,
            "real_filesystem_mutation": False,
        }

    allowed = False
    reason = "outside_workspace_home_policy"
    normalized = requested.replace("\\", "/")
    if normalized.startswith("../") or "/../" in normalized:
        allowed = False
        reason = "parent_traversal_not_allowed"
    elif (
        normalized.startswith(("~", "home/", "workspace/", "./"))
        or not _looks_absolute_path(requested)
    ):
        allowed = True
        reason = "relative_or_alias_path_within_workspace_or_home"
    else:
        try:
            path = Path(requested).expanduser().resolve(strict=False)
            home = Path.home().resolve(strict=False)
            workspace = Path.cwd().resolve(strict=False)
            allowed = path.is_relative_to(home) or path.is_relative_to(workspace)
            reason = "within_home_or_workspace" if allowed else reason
        except (OSError, RuntimeError, ValueError):
            reason = "unparseable_path"

    return {
        "policy": "workspace_or_home_only",
        "requested_path_preview": content_preview(requested, limit=120),
        "allowed": allowed,
        "reason": reason,
        "path_exists_checked": False,
        "real_filesystem_mutation": False,
    }


def _looks_absolute_path(value: str) -> bool:
    normalized = value.strip().replace("\\", "/")
    return normalized.startswith("/") or (len(normalized) >= 3 and normalized[1:3] == ":/")


def _first_context_text(
    app_context: Mapping[str, Any] | None,
    keys: tuple[str, ...],
) -> str:
    if app_context is None:
        return ""
    for key in keys:
        text = _optional_text(app_context.get(key), max_length=240)
        if text:
            return text
    return ""


def _strip_goal_terms(goal: str, terms: tuple[str, ...]) -> str:
    cleaned = goal
    for term in terms:
        cleaned = cleaned.replace(term, " ")
        cleaned = cleaned.replace(term.capitalize(), " ")
    return _optional_text(" ".join(cleaned.split()), max_length=240)


def _optional_text(value: Any, *, max_length: int) -> str:
    if value is None or not isinstance(value, str):
        return ""
    cleaned = " ".join(value.strip().split())
    if len(cleaned) > max_length:
        return cleaned[:max_length]
    return cleaned


def _normalize(value: str) -> str:
    return " ".join(value.strip().casefold().split())
