from __future__ import annotations

import importlib.util
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from atlas.ui.diagnostics import DiagnosticExportResult
from atlas.ui.settings import SettingsViewModel
from atlas.ui.status import StatusModel


class DesktopShellBackend(StrEnum):
    HEADLESS = "headless"
    PYSTRAY_PYWEBVIEW = "pystray_pywebview"


@dataclass(frozen=True)
class DesktopShellDecision:
    backend: DesktopShellBackend
    tray_library: str
    window_library: str
    dependency_policy: str
    rationale: tuple[str, ...]
    source_urls: tuple[str, ...]


PHASE8_DESKTOP_SHELL_DECISION = DesktopShellDecision(
    backend=DesktopShellBackend.PYSTRAY_PYWEBVIEW,
    tray_library="pystray",
    window_library="pywebview",
    dependency_policy=(
        "Keep both libraries optional and lazy-loaded until the first real Windows "
        "shell adapter lands."
    ),
    rationale=(
        "pystray gives a small system tray/menu surface that matches TrayApp quick actions.",
        "pywebview gives a native desktop window for settings, memory privacy and diagnostics.",
        "The existing headless UI contract remains the default deterministic adapter.",
    ),
    source_urls=(
        "https://pystray.readthedocs.io/en/latest/usage.html",
        "https://pywebview.idepy.com/en/guide/",
    ),
)


class DesktopShellUnavailable(RuntimeError):
    pass


class DesktopShellAdapter(Protocol):
    @property
    def backend_id(self) -> str:
        raise NotImplementedError

    def start(self) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def sync_status(self, status: StatusModel) -> None:
        raise NotImplementedError

    def show_settings(self, view: SettingsViewModel) -> None:
        raise NotImplementedError

    def show_diagnostic_export_result(self, result: DiagnosticExportResult) -> None:
        raise NotImplementedError


@dataclass
class HeadlessDesktopShellAdapter:
    running: bool = False
    status_snapshots: list[StatusModel] = field(default_factory=list)
    settings_views: list[SettingsViewModel] = field(default_factory=list)
    diagnostic_results: list[DiagnosticExportResult] = field(default_factory=list)

    @property
    def backend_id(self) -> str:
        return DesktopShellBackend.HEADLESS.value

    def start(self) -> None:
        self.running = True

    def stop(self) -> None:
        self.running = False

    def sync_status(self, status: StatusModel) -> None:
        self.status_snapshots.append(status)

    def show_settings(self, view: SettingsViewModel) -> None:
        self.settings_views.append(view)

    def show_diagnostic_export_result(self, result: DiagnosticExportResult) -> None:
        self.diagnostic_results.append(result)


@dataclass
class OptionalWindowsDesktopShellAdapter:
    decision: DesktopShellDecision = PHASE8_DESKTOP_SHELL_DECISION
    running: bool = False

    @property
    def backend_id(self) -> str:
        return self.decision.backend.value

    @property
    def missing_modules(self) -> tuple[str, ...]:
        module_names = ("pystray", "webview")
        return tuple(name for name in module_names if importlib.util.find_spec(name) is None)

    def start(self) -> None:
        missing = self.missing_modules
        if missing:
            joined = ", ".join(missing)
            raise DesktopShellUnavailable(f"Desktop shell libraries are not installed: {joined}")
        self.running = True

    def stop(self) -> None:
        self.running = False

    def sync_status(self, status: StatusModel) -> None:
        _ = status

    def show_settings(self, view: SettingsViewModel) -> None:
        _ = view

    def show_diagnostic_export_result(self, result: DiagnosticExportResult) -> None:
        _ = result


def create_desktop_shell_adapter(
    backend: DesktopShellBackend | str = DesktopShellBackend.HEADLESS,
) -> DesktopShellAdapter:
    normalized = DesktopShellBackend(str(backend))
    if normalized is DesktopShellBackend.HEADLESS:
        return HeadlessDesktopShellAdapter()
    if normalized is DesktopShellBackend.PYSTRAY_PYWEBVIEW:
        return OptionalWindowsDesktopShellAdapter()
    raise DesktopShellUnavailable(f"Unsupported desktop shell backend: {backend}")
