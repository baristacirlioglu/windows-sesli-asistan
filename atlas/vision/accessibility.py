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
