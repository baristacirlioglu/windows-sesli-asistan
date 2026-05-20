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


def file_explorer_like_text_blocks() -> tuple[TextBlock, ...]:
    return (
        TextBlock(
            text="Downloads",
            bounds=Bounds(x=188, y=102, width=124, height=24),
            confidence=0.95,
            source="fake.file_explorer",
        ),
        TextBlock(
            text="Search Downloads",
            bounds=Bounds(x=986, y=101, width=190, height=24),
            confidence=0.92,
            source="fake.file_explorer",
        ),
        TextBlock(
            text="quarterly-report.pdf",
            bounds=Bounds(x=230, y=242, width=236, height=24),
            confidence=0.94,
            source="fake.file_explorer",
        ),
        TextBlock(
            text="Open",
            bounds=Bounds(x=40, y=54, width=48, height=20),
            confidence=0.90,
            source="fake.file_explorer",
        ),
    )


def vscode_like_text_blocks() -> tuple[TextBlock, ...]:
    return (
        TextBlock(
            text="windows-sesli-asistan",
            bounds=Bounds(x=48, y=112, width=214, height=22),
            confidence=0.95,
            source="fake.vscode",
        ),
        TextBlock(
            text="Go to File",
            bounds=Bounds(x=372, y=90, width=116, height=24),
            confidence=0.93,
            source="fake.vscode",
        ),
        TextBlock(
            text="atlas/agent/app_packs.py",
            bounds=Bounds(x=324, y=48, width=198, height=22),
            confidence=0.92,
            source="fake.vscode",
        ),
        TextBlock(
            text="Terminal",
            bounds=Bounds(x=334, y=616, width=82, height=22),
            confidence=0.94,
            source="fake.vscode",
        ),
    )


def youtube_web_media_like_text_blocks() -> tuple[TextBlock, ...]:
    return (
        TextBlock(
            text="Search YouTube",
            bounds=Bounds(x=368, y=56, width=152, height=24),
            confidence=0.93,
            source="fake.web_media",
        ),
        TextBlock(
            text="Lo-fi beats for focus",
            bounds=Bounds(x=118, y=552, width=264, height=30),
            confidence=0.94,
            source="fake.web_media",
        ),
        TextBlock(
            text="Pause",
            bounds=Bounds(x=96, y=492, width=44, height=20),
            confidence=0.91,
            source="fake.web_media",
        ),
        TextBlock(
            text="Playing",
            bounds=Bounds(x=150, y=496, width=82, height=22),
            confidence=0.90,
            source="fake.web_media",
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
        *file_explorer_like_text_blocks(),
        *vscode_like_text_blocks(),
        *youtube_web_media_like_text_blocks(),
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
