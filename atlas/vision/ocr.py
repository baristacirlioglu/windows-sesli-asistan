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


def spotify_like_text_blocks() -> tuple[TextBlock, ...]:
    return (
        TextBlock(
            text="Search",
            bounds=Bounds(x=88, y=96, width=92, height=26),
            confidence=0.96,
            source="fake.spotify",
        ),
        TextBlock(
            text="Daft Punk Get Lucky",
            bounds=Bounds(x=212, y=220, width=252, height=24),
            confidence=0.94,
            source="fake.spotify",
        ),
        TextBlock(
            text="Play",
            bounds=Bounds(x=112, y=622, width=32, height=18),
            confidence=0.91,
            source="fake.spotify",
        ),
    )


def whatsapp_like_text_blocks() -> tuple[TextBlock, ...]:
    return (
        TextBlock(
            text="New chat",
            bounds=Bounds(x=52, y=82, width=84, height=22),
            confidence=0.95,
            source="fake.whatsapp",
        ),
        TextBlock(
            text="Search or start new chat",
            bounds=Bounds(x=36, y=132, width=260, height=24),
            confidence=0.92,
            source="fake.whatsapp",
        ),
        TextBlock(
            text="Ayse",
            bounds=Bounds(x=78, y=198, width=72, height=24),
            confidence=0.93,
            source="fake.whatsapp",
        ),
        TextBlock(
            text="Type a message",
            bounds=Bounds(x=404, y=700, width=142, height=24),
            confidence=0.91,
            source="fake.whatsapp",
        ),
    )


def browser_like_text_blocks() -> tuple[TextBlock, ...]:
    return (
        TextBlock(
            text="Address and search bar",
            bounds=Bounds(x=154, y=58, width=248, height=22),
            confidence=0.90,
            source="fake.browser",
        ),
        TextBlock(
            text="Atlas docs",
            bounds=Bounds(x=34, y=17, width=118, height=22),
            confidence=0.94,
            source="fake.browser",
        ),
        TextBlock(
            text="Atlas Phase 24 browser fixture",
            bounds=Bounds(x=94, y=170, width=340, height=30),
            confidence=0.91,
            source="fake.browser",
        ),
    )


def secret_like_text_blocks() -> tuple[TextBlock, ...]:
    return (
        TextBlock(
            text="Search password=hunter2 sk-1234567890abcd",
            bounds=Bounds(x=92, y=562, width=396, height=24),
            confidence=0.88,
            source="fake.secret",
        ),
    )


def _default_text_blocks() -> tuple[TextBlock, ...]:
    return (
        *spotify_like_text_blocks(),
        *whatsapp_like_text_blocks(),
        *browser_like_text_blocks(),
        *secret_like_text_blocks(),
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
