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


def _default_accessibility_elements() -> tuple[AccessibilityElement, ...]:
    return (
        AccessibilityElement(
            element_id="fake-search-input",
            role="edit",
            name="Search",
            value="",
            bounds=Bounds(x=86, y=128, width=360, height=36),
            enabled=True,
            focused=False,
            source="fake",
        ),
        AccessibilityElement(
            element_id="fake-play-button",
            role="button",
            name="Play",
            value="",
            bounds=Bounds(x=104, y=610, width=42, height=42),
            enabled=True,
            focused=False,
            source="fake",
        ),
        AccessibilityElement(
            element_id="fake-new-chat-button",
            role="button",
            name="New chat",
            value="",
            bounds=Bounds(x=1180, y=80, width=88, height=32),
            enabled=True,
            focused=False,
            source="fake",
        ),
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
