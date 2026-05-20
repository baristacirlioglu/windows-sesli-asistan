from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from atlas.vision.models import AccessibilityElement, ActiveWindowMetadata, Bounds


class AccessibilityProviderError(RuntimeError):
    pass


class AccessibilityProvider(Protocol):
    provider_name: str

    def elements(self, window: ActiveWindowMetadata) -> tuple[AccessibilityElement, ...]:
        raise NotImplementedError


def spotify_like_accessibility_elements() -> tuple[AccessibilityElement, ...]:
    return (
        AccessibilityElement(
            element_id="spotify-search-edit",
            role="edit",
            name="Search",
            value="",
            bounds=Bounds(x=84, y=92, width=392, height=38),
            enabled=True,
            focused=False,
            source="fake.spotify",
        ),
        AccessibilityElement(
            element_id="spotify-play-button",
            role="button",
            name="Play",
            value="",
            bounds=Bounds(x=100, y=612, width=42, height=42),
            enabled=True,
            focused=False,
            source="fake.spotify",
        ),
        AccessibilityElement(
            element_id="spotify-result-get-lucky",
            role="text",
            name="Daft Punk - Get Lucky",
            value="Song result",
            bounds=Bounds(x=212, y=220, width=284, height=26),
            enabled=True,
            focused=False,
            source="fake.spotify",
        ),
    )


def whatsapp_like_accessibility_elements() -> tuple[AccessibilityElement, ...]:
    return (
        AccessibilityElement(
            element_id="whatsapp-new-chat-button",
            role="button",
            name="New chat",
            value="",
            bounds=Bounds(x=48, y=74, width=96, height=34),
            enabled=True,
            focused=False,
            source="fake.whatsapp",
        ),
        AccessibilityElement(
            element_id="whatsapp-search-edit",
            role="edit",
            name="Search or start new chat",
            value="",
            bounds=Bounds(x=32, y=126, width=316, height=36),
            enabled=True,
            focused=False,
            source="fake.whatsapp",
        ),
        AccessibilityElement(
            element_id="whatsapp-chat-ayse",
            role="text",
            name="Ayse",
            value="Chat list item",
            bounds=Bounds(x=76, y=196, width=210, height=28),
            enabled=True,
            focused=False,
            source="fake.whatsapp",
        ),
        AccessibilityElement(
            element_id="whatsapp-message-compose-edit",
            role="edit",
            name="Type a message",
            value="",
            bounds=Bounds(x=396, y=690, width=742, height=42),
            enabled=True,
            focused=False,
            source="fake.whatsapp",
        ),
    )


def browser_like_accessibility_elements() -> tuple[AccessibilityElement, ...]:
    return (
        AccessibilityElement(
            element_id="browser-address-search-edit",
            role="edit",
            name="Address and search bar",
            value="",
            bounds=Bounds(x=148, y=52, width=720, height=34),
            enabled=True,
            focused=True,
            source="fake.browser",
        ),
        AccessibilityElement(
            element_id="browser-active-tab",
            role="tab",
            name="Atlas docs",
            value="selected",
            bounds=Bounds(x=18, y=10, width=220, height=34),
            enabled=True,
            focused=False,
            source="fake.browser",
        ),
        AccessibilityElement(
            element_id="browser-reload-button",
            role="button",
            name="Reload",
            value="",
            bounds=Bounds(x=104, y=52, width=34, height=34),
            enabled=True,
            focused=False,
            source="fake.browser",
        ),
        AccessibilityElement(
            element_id="browser-page-heading",
            role="text",
            name="Atlas Phase 24 browser fixture",
            value="Page text",
            bounds=Bounds(x=92, y=168, width=360, height=32),
            enabled=True,
            focused=False,
            source="fake.browser",
        ),
    )


def file_explorer_like_accessibility_elements() -> tuple[AccessibilityElement, ...]:
    return (
        AccessibilityElement(
            element_id="explorer-current-folder-text",
            role="text",
            name="Downloads",
            value="Current folder",
            bounds=Bounds(x=184, y=98, width=140, height=28),
            enabled=True,
            focused=False,
            source="fake.file_explorer",
        ),
        AccessibilityElement(
            element_id="explorer-search-edit",
            role="edit",
            name="Search Downloads",
            value="",
            bounds=Bounds(x=980, y=96, width=320, height=32),
            enabled=True,
            focused=False,
            source="fake.file_explorer",
        ),
        AccessibilityElement(
            element_id="explorer-file-quarterly-report",
            role="text",
            name="quarterly-report.pdf",
            value="Visible file item",
            bounds=Bounds(x=226, y=238, width=260, height=28),
            enabled=True,
            focused=False,
            source="fake.file_explorer",
        ),
        AccessibilityElement(
            element_id="explorer-open-button",
            role="button",
            name="Open",
            value="",
            bounds=Bounds(x=34, y=48, width=64, height=32),
            enabled=True,
            focused=False,
            source="fake.file_explorer",
        ),
    )


def vscode_like_accessibility_elements() -> tuple[AccessibilityElement, ...]:
    return (
        AccessibilityElement(
            element_id="vscode-project-root-text",
            role="text",
            name="windows-sesli-asistan",
            value="Workspace folder",
            bounds=Bounds(x=46, y=108, width=220, height=24),
            enabled=True,
            focused=False,
            source="fake.vscode",
        ),
        AccessibilityElement(
            element_id="vscode-quick-open-edit",
            role="edit",
            name="Go to File",
            value="",
            bounds=Bounds(x=364, y=82, width=640, height=38),
            enabled=True,
            focused=True,
            source="fake.vscode",
        ),
        AccessibilityElement(
            element_id="vscode-file-app-packs-tab",
            role="tab",
            name="atlas/agent/app_packs.py",
            value="Open editor tab",
            bounds=Bounds(x=318, y=42, width=210, height=34),
            enabled=True,
            focused=False,
            source="fake.vscode",
        ),
        AccessibilityElement(
            element_id="vscode-terminal-tab",
            role="tab",
            name="Terminal",
            value="Panel tab",
            bounds=Bounds(x=328, y=610, width=96, height=30),
            enabled=True,
            focused=False,
            source="fake.vscode",
        ),
    )


def youtube_web_media_like_accessibility_elements() -> tuple[AccessibilityElement, ...]:
    return (
        AccessibilityElement(
            element_id="youtube-search-edit",
            role="edit",
            name="Search YouTube",
            value="",
            bounds=Bounds(x=360, y=50, width=520, height=36),
            enabled=True,
            focused=False,
            source="fake.web_media",
        ),
        AccessibilityElement(
            element_id="youtube-video-title",
            role="text",
            name="Lo-fi beats for focus",
            value="Video title",
            bounds=Bounds(x=116, y=548, width=420, height=32),
            enabled=True,
            focused=False,
            source="fake.web_media",
        ),
        AccessibilityElement(
            element_id="youtube-play-pause-button",
            role="button",
            name="Pause",
            value="Media control",
            bounds=Bounds(x=90, y=484, width=46, height=42),
            enabled=True,
            focused=False,
            source="fake.web_media",
        ),
        AccessibilityElement(
            element_id="youtube-player-status-text",
            role="text",
            name="Playing",
            value="Media state",
            bounds=Bounds(x=146, y=492, width=96, height=24),
            enabled=True,
            focused=False,
            source="fake.web_media",
        ),
    )


def secret_like_accessibility_elements() -> tuple[AccessibilityElement, ...]:
    return (
        AccessibilityElement(
            element_id="secret-token-field",
            role="edit",
            name="Token token=abc123456",
            value="password=hunter2",
            bounds=Bounds(x=92, y=520, width=340, height=34),
            enabled=True,
            focused=False,
            source="fake.secret",
        ),
    )


def _default_accessibility_elements() -> tuple[AccessibilityElement, ...]:
    return (
        *spotify_like_accessibility_elements(),
        *whatsapp_like_accessibility_elements(),
        *browser_like_accessibility_elements(),
        *file_explorer_like_accessibility_elements(),
        *vscode_like_accessibility_elements(),
        *youtube_web_media_like_accessibility_elements(),
        *secret_like_accessibility_elements(),
    )


@dataclass
class FakeAccessibilityProvider:
    accessibility_elements: tuple[AccessibilityElement, ...] = field(
        default_factory=_default_accessibility_elements
    )
    provider_name: str = "fake"
    calls: int = 0

    def elements(self, window: ActiveWindowMetadata) -> tuple[AccessibilityElement, ...]:
        _ = window
        self.calls += 1
        return tuple(self.accessibility_elements)
