from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from atlas.safety.masking import sanitize_text
from atlas.vision.models import ActiveWindowMetadata, ScreenCaptureMetadata, TextBlock
from atlas.vision.ocr import FakeScreenTextProvider, ScreenTextProvider
from atlas.vision.screen_capture import (
    FakeScreenCaptureProvider,
    ScreenCaptureError,
    ScreenCaptureProvider,
    UnsupportedScreenCaptureProvider,
)
from atlas.vision.window_context import FakeWindowMetadataProvider, WindowMetadataProvider


@dataclass(frozen=True)
class ScreenContextSettings:
    enabled: bool = False
    capture_provider: str = "fake"
    observe_interval_ms: int = 1000
    max_frame_bytes: int = 262144
    max_text_blocks: int = 20
    max_metadata_items: int = 50

    @classmethod
    def from_config(cls, config: Any | None) -> ScreenContextSettings:
        if config is None:
            return cls()
        return cls(
            enabled=bool(getattr(config, "screen_context_enabled", False)),
            capture_provider=str(getattr(config, "screen_capture_provider", "fake") or "fake")
            .strip()
            .casefold(),
            observe_interval_ms=_bounded_int(
                getattr(config, "screen_observe_interval_ms", 1000),
                default=1000,
                minimum=100,
                maximum=60000,
            ),
            max_frame_bytes=_bounded_int(
                getattr(config, "screen_max_frame_bytes", 262144),
                default=262144,
                minimum=0,
                maximum=10 * 1024 * 1024,
            ),
            max_text_blocks=_bounded_int(
                getattr(config, "screen_max_text_blocks", 20),
                default=20,
                minimum=0,
                maximum=200,
            ),
            max_metadata_items=_bounded_int(
                getattr(config, "screen_max_metadata_items", 50),
                default=50,
                minimum=1,
                maximum=1000,
            ),
        )


@dataclass(frozen=True)
class ScreenObservation:
    enabled: bool
    paused: bool
    observe_attempted: bool
    capture_provider: str
    observe_interval_ms: int
    active_window: ActiveWindowMetadata | None = None
    frame: ScreenCaptureMetadata | None = None
    text_blocks: tuple[TextBlock, ...] = field(default_factory=tuple)
    provider_available: bool = True
    error: str | None = None

    def to_tool_data(
        self,
        *,
        max_text_blocks: int,
        max_metadata_items: int,
    ) -> dict[str, Any]:
        visible_text = tuple(self.text_blocks[: max(0, max_text_blocks)])
        runtime_state = _runtime_state(enabled=self.enabled, paused=self.paused)
        return {
            "screen_context_enabled": self.enabled,
            "screen_context_paused": self.paused,
            "screen_context_state": _indicator_state(enabled=self.enabled, paused=self.paused),
            "runtime_state": runtime_state,
            "observe_attempted": self.observe_attempted,
            "capture_provider": sanitize_text(self.capture_provider),
            "provider_available": self.provider_available,
            "observe_interval_ms": self.observe_interval_ms,
            "active_window": self.active_window.to_safe_dict() if self.active_window else None,
            "screenshot": {
                "captured": self.frame is not None,
                "metadata": self.frame.to_safe_dict() if self.frame else None,
                "full_frame_included": False,
                "persistent_recording": False,
            },
            "text_blocks": [block.to_safe_dict() for block in visible_text],
            "text_block_count": len(self.text_blocks),
            "metadata_limit": max_metadata_items,
            "privacy": {
                "masked": True,
                "full_screenshot_dumped": False,
                "persistent_recording": False,
                "real_desktop_mutation": False,
            },
            "error": sanitize_text(self.error) if self.error else None,
        }


class ScreenContextObserver:
    def __init__(
        self,
        *,
        settings: ScreenContextSettings | None = None,
        capture_provider: ScreenCaptureProvider | None = None,
        window_provider: WindowMetadataProvider | None = None,
        text_provider: ScreenTextProvider | None = None,
        provider_available: bool = True,
    ) -> None:
        self.settings = settings or ScreenContextSettings()
        self.capture_provider = capture_provider or FakeScreenCaptureProvider()
        self.window_provider = window_provider or FakeWindowMetadataProvider()
        self.text_provider = text_provider or FakeScreenTextProvider()
        self.provider_available = provider_available
        self._paused = False

    @property
    def paused(self) -> bool:
        return self._paused

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False

    def observe(
        self,
        *,
        include_screenshot_metadata: bool = True,
        include_text: bool = True,
        max_text_blocks: int | None = None,
    ) -> ScreenObservation:
        if not self.settings.enabled:
            return ScreenObservation(
                enabled=False,
                paused=False,
                observe_attempted=False,
                capture_provider=self.settings.capture_provider,
                observe_interval_ms=self.settings.observe_interval_ms,
                provider_available=self.provider_available,
            )

        if self._paused:
            return ScreenObservation(
                enabled=True,
                paused=True,
                observe_attempted=False,
                capture_provider=self.settings.capture_provider,
                observe_interval_ms=self.settings.observe_interval_ms,
                provider_available=self.provider_available,
                error="Screen context is paused.",
            )

        if not self.provider_available:
            return ScreenObservation(
                enabled=True,
                paused=False,
                observe_attempted=False,
                capture_provider=self.settings.capture_provider,
                observe_interval_ms=self.settings.observe_interval_ms,
                provider_available=False,
                error=f"Screen capture provider is not supported: {self.settings.capture_provider}",
            )

        try:
            active_window = self.window_provider.active_window()
            frame = (
                self.capture_provider.capture_active_window(active_window)
                if include_screenshot_metadata
                else None
            )
        except ScreenCaptureError as exc:
            return ScreenObservation(
                enabled=True,
                paused=False,
                observe_attempted=True,
                capture_provider=self.settings.capture_provider,
                observe_interval_ms=self.settings.observe_interval_ms,
                provider_available=False,
                error=str(exc),
            )

        if frame and frame.byte_size > self.settings.max_frame_bytes:
            return ScreenObservation(
                enabled=True,
                paused=False,
                observe_attempted=True,
                capture_provider=self.settings.capture_provider,
                observe_interval_ms=self.settings.observe_interval_ms,
                active_window=active_window,
                provider_available=True,
                error="Captured frame exceeded ATLAS_SCREEN_MAX_FRAME_BYTES.",
            )

        requested_text_limit = (
            self.settings.max_text_blocks if max_text_blocks is None else max(0, max_text_blocks)
        )
        text_limit = min(self.settings.max_text_blocks, requested_text_limit)
        text_blocks: tuple[TextBlock, ...] = ()
        if include_text and text_limit > 0:
            text_blocks = self.text_provider.visible_text(active_window, frame)[:text_limit]

        return ScreenObservation(
            enabled=True,
            paused=False,
            observe_attempted=True,
            capture_provider=self.settings.capture_provider,
            observe_interval_ms=self.settings.observe_interval_ms,
            active_window=active_window,
            frame=frame,
            text_blocks=text_blocks,
            provider_available=True,
        )


def build_screen_context_observer_from_config(config: Any | None) -> ScreenContextObserver:
    settings = ScreenContextSettings.from_config(config)
    if settings.capture_provider != "fake":
        return ScreenContextObserver(
            settings=settings,
            capture_provider=UnsupportedScreenCaptureProvider(settings.capture_provider),
            provider_available=False,
        )
    return ScreenContextObserver(settings=settings)


def _bounded_int(value: Any, *, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _indicator_state(*, enabled: bool, paused: bool) -> str:
    if not enabled:
        return "off"
    if paused:
        return "paused"
    return "on"


def _runtime_state(*, enabled: bool, paused: bool) -> str:
    if not enabled:
        return "disabled"
    if paused:
        return "paused"
    return "running"
