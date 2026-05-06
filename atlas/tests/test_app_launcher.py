from __future__ import annotations

from atlas.tools.app_launcher import AppLauncherTool


def test_app_launcher_rejects_non_whitelisted_app() -> None:
    launched: list[list[str]] = []
    tool = AppLauncherTool(
        launcher=lambda command: launched.append(list(command)),
        discoverer=lambda executable: None,
    )

    result = tool.run({"app": "unknown app"})

    assert not result.success
    assert "not found" in (result.error or "")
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


def test_app_launcher_accepts_common_turkish_aliases() -> None:
    launched: list[list[str]] = []
    tool = AppLauncherTool(
        launcher=lambda command: launched.append(list(command)),
        discoverer=lambda executable: None,
    )

    result = tool.run({"app": "hesap makinesi"})

    assert result.success
    assert launched == [["calc"]]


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


def test_app_launcher_opens_discovered_installed_app_without_whitelist() -> None:
    launched: list[list[str]] = []
    tool = AppLauncherTool(
        launcher=lambda command: launched.append(list(command)),
        discoverer=lambda executable: (
            ("C:/Apps/WhatsApp/WhatsApp.exe", "start_menu_shortcut")
            if executable in {"wahtsapp", "WhatsApp"}
            else None
        ),
    )

    result = tool.run({"app": "wahtsapp"})

    assert result.success
    assert launched == [["C:/Apps/WhatsApp/WhatsApp.exe"]]
    assert result.data["discovery_source"] == "start_menu_shortcut"


def test_app_launcher_opens_discovered_non_whitelisted_app() -> None:
    launched: list[list[str]] = []
    tool = AppLauncherTool(
        launcher=lambda command: launched.append(list(command)),
        discoverer=lambda executable: (
            ("C:/Apps/Custom/Custom.exe", "start_menu_shortcut")
            if executable == "Custom Notes"
            else None
        ),
    )

    result = tool.run({"app": "Custom Notes"})

    assert result.success
    assert launched == [["C:/Apps/Custom/Custom.exe"]]
    assert result.data["discovery_source"] == "start_menu_shortcut"


def test_app_launcher_uses_shell_open_for_store_apps() -> None:
    launched: list[list[str]] = []
    tool = AppLauncherTool(
        launcher=lambda command: launched.append(list(command)),
        discoverer=lambda executable: (
            ("shell:AppsFolder\\WhatsApp.App_123!App", "windows_start_apps")
            if executable == "WhatsApp"
            else None
        ),
    )

    result = tool.run({"app": "whatsapp"})

    assert result.success
    assert launched == [["__atlas_shell_open__", "shell:AppsFolder\\WhatsApp.App_123!App"]]
    assert result.data["discovery_source"] == "windows_start_apps"
