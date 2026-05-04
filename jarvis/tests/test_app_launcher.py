from __future__ import annotations

from jarvis.tools.app_launcher import AppLauncherTool


def test_app_launcher_rejects_non_whitelisted_app() -> None:
    launched: list[list[str]] = []
    tool = AppLauncherTool(launcher=lambda command: launched.append(list(command)))

    result = tool.run({"app": "notepad"})

    assert not result.success
    assert "not allowed" in (result.error or "")
    assert launched == []


def test_app_launcher_accepts_whitelisted_app() -> None:
    launched: list[list[str]] = []
    tool = AppLauncherTool(launcher=lambda command: launched.append(list(command)))

    result = tool.run({"app": "chrome"})

    assert result.success
    assert launched == [["chrome"]]
