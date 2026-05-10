from __future__ import annotations

from pathlib import Path

from atlas.app.main import build_default_registry
from atlas.safety.risk import RiskLevel
from atlas.tools.controlled_actions import (
    ControlledAppActionTool,
    ControlledBrowserActionTool,
)


def test_controlled_browser_schema_exposes_typed_actions() -> None:
    schema = ControlledBrowserActionTool().realtime_schema()

    properties = schema["parameters"]["properties"]
    assert properties["action"]["enum"] == ["open_url", "search_web", "search_youtube"]
    assert properties["target_browser"]["enum"] == [
        "default",
        "chrome",
        "edge",
        "firefox",
        "brave",
    ]
    assert schema["parameters"]["additionalProperties"] is False


def test_controlled_browser_search_youtube_can_target_chrome_without_real_browser() -> None:
    opened_default: list[str] = []
    launched: list[tuple[str, str]] = []
    tool = ControlledBrowserActionTool(
        opener=lambda url: opened_default.append(url) or True,
        browser_launcher=lambda browser, url: launched.append((browser, url)) or True,
    )

    result = tool.run(
        {
            "action": "search_youtube",
            "target_browser": "chrome",
            "query": "atlas assistant demo",
        }
    )

    assert result.success
    assert opened_default == []
    assert launched == [
        (
            "chrome",
            "https://www.youtube.com/results?search_query=atlas+assistant+demo",
        )
    ]
    assert result.data["target_browser"] == "chrome"
    assert result.data["policy"] == "typed_http_https_browser_actions_only"
    assert tool.get_risk_level({"target_browser": "chrome"}) is RiskLevel.MEDIUM


def test_controlled_browser_default_open_url_keeps_http_https_policy() -> None:
    opened: list[str] = []
    tool = ControlledBrowserActionTool(opener=lambda url: opened.append(url) or True)

    ok = tool.run({"action": "open_url", "url": "HTTPS://Example.COM/a?b=1"})
    rejected = tool.run({"action": "open_url", "url": "file:///C:/Windows/System32"})

    assert ok.success
    assert opened == ["https://example.com/a?b=1"]
    assert ok.data["target_browser"] == "default"
    assert tool.get_risk_level({"target_browser": "default"}) is RiskLevel.LOW
    assert not rejected.success
    assert rejected.data["opened"] is False


def test_controlled_app_open_app_uses_whitelist_and_fake_launcher() -> None:
    launched: list[tuple[str, ...]] = []
    tool = ControlledAppActionTool(
        launcher=lambda command: launched.append(tuple(command)),
        discoverer=lambda executable: None,
    )

    ok = tool.run({"action": "open_app", "app": "Chrome'u ac"})
    rejected = tool.run({"action": "open_app", "app": "Unknown Notes"})

    assert ok.success
    assert launched == [("chrome",)]
    assert ok.data["canonical_app"] == "chrome"
    assert ok.data["delegated_tool_name"] == "app.launch"
    assert ok.data["policy"] == "controlled_whitelisted_app_actions_only"
    assert not rejected.success
    assert rejected.data["launched"] is False


def test_controlled_app_opens_current_workspace_in_vscode_with_fake_launcher(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    launched: list[tuple[str, ...]] = []
    tool = ControlledAppActionTool(
        workspace_root=workspace,
        home_root=tmp_path,
        launcher=lambda command: launched.append(tuple(command)),
        discoverer=lambda executable: None,
    )

    result = tool.run({"action": "open_vscode_project"})

    assert result.success
    assert launched == [("code", str(workspace.resolve()))]
    assert result.data["action"] == "open_vscode_project"
    assert result.data["project_path"] == str(workspace.resolve())
    assert result.data["policy"] == "existing_directory_under_workspace_or_home"


def test_controlled_app_vscode_project_rejects_outside_allowed_roots(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    home = tmp_path / "home"
    outside = tmp_path / "outside"
    workspace.mkdir()
    home.mkdir()
    outside.mkdir()
    launched: list[tuple[str, ...]] = []
    tool = ControlledAppActionTool(
        workspace_root=workspace,
        home_root=home,
        launcher=lambda command: launched.append(tuple(command)),
        discoverer=lambda executable: None,
    )

    result = tool.run({"action": "open_vscode_project", "project_path": str(outside)})

    assert not result.success
    assert result.error == "Project path must stay inside the Atlas workspace or user home."
    assert launched == []


def test_default_registry_includes_phase21e_controlled_action_tools() -> None:
    schemas = {schema["name"]: schema for schema in build_default_registry().realtime_schemas()}

    assert "browser_controlled_action" in schemas
    assert "app_controlled_action" in schemas
