from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from atlas.vision.models import ActiveWindowMetadata, Bounds, ScreenCaptureMetadata, TextBlock


class ScreenTextProvider(Protocol):
    provider_name: str

    def visible_text(
        self,
        window: ActiveWindowMetadata,
        frame: ScreenCaptureMetadata | None,
    ) -> tuple[TextBlock, ...]:
        raise NotImplementedError


def _default_text_blocks() -> tuple[TextBlock, ...]:
    return (
        TextBlock(
            text="Atlas fake screen context ready",
            bounds=Bounds(x=80, y=88, width=340, height=28),
            confidence=0.99,
            source="fake",
        ),
    )


@dataclass
class FakeScreenTextProvider:
    text_blocks: tuple[TextBlock, ...] = field(default_factory=_default_text_blocks)
    provider_name: str = "fake"
    calls: int = 0

    def visible_text(
        self,
        window: ActiveWindowMetadata,
        frame: ScreenCaptureMetadata | None,
    ) -> tuple[TextBlock, ...]:
        _ = window
        _ = frame
        self.calls += 1
        return tuple(self.text_blocks)
