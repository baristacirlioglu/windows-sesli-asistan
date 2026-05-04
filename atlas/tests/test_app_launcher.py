from __future__ import annotations

from atlas.tools.app_launcher import AppLauncherTool


def test_app_launcher_rejects_non_whitelisted_app() -> None:
    launched: list[list[str]] = []
    tool = AppLauncherTool(
        launcher=lambda command: launched.append(list(command)),
        discoverer=lambda executable: None,
    )

    result = tool.run({"app": "notepad"})

    assert not result.success
    assert "not allowed" in (result.error or "")
    assert launched == []


def test_app_launcher_accepts_whitelisted_app() -> None:
    launched: list[list[str]] = []
    tool = AppLauncherTool(
        launcher=lambda command: launched.append(list(command)),
        discoverer=lambda executable: None,
    )

    result = tool.run({"app": "chrome"})

    assert result.success
    assert launched == [["chrome"]]


def test_app_launcher_uses_discovered_whitelisted_command() -> None:
    launched: list[list[str]] = []
    tool = AppLauncherTool(
        whitelist={"custom app": ("custom.exe", "--profile", "default")},
        launcher=lambda command: launched.append(list(command)),
        discoverer=lambda executable: (
            ("C:/Apps/custom.exe", "path") if executable == "custom.exe" else None
        ),
    )

    result = tool.run({"app": "Custom App"})

    assert result.success
    assert launched == [["C:/Apps/custom.exe", "--profile", "default"]]
    assert result.data["discovery_source"] == "path"
    assert result.data["allowed"] is True
