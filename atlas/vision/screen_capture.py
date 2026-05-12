from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from atlas.vision.models import ActiveWindowMetadata, ScreenCaptureMetadata, utc_timestamp


class ScreenCaptureError(RuntimeError):
    pass


class ScreenCaptureProvider(Protocol):
    provider_name: str

    def capture_active_window(
        self,
        window: ActiveWindowMetadata,
    ) -> ScreenCaptureMetadata:
        raise NotImplementedError


@dataclass
class FakeScreenCaptureProvider:
    width: int = 1280
    height: int = 720
    byte_size: int = 0
    image_format: str = "fake-metadata"
    provider_name: str = "fake"
    calls: int = 0

    def capture_active_window(
        self,
        window: ActiveWindowMetadata,
    ) -> ScreenCaptureMetadata:
        self.calls += 1
        return ScreenCaptureMetadata(
            width=max(1, int(self.width)),
            height=max(1, int(self.height)),
            monitor_id=window.monitor_id,
            provider_name=self.provider_name,
            image_format=self.image_format,
            byte_size=max(0, int(self.byte_size)),
            captured_at_utc=utc_timestamp(),
        )


@dataclass(frozen=True)
class UnsupportedScreenCaptureProvider:
    requested_provider: str
    provider_name: str = "unsupported"

    def capture_active_window(
        self,
        window: ActiveWindowMetadata,
    ) -> ScreenCaptureMetadata:
        _ = window
        raise ScreenCaptureError(
            f"Screen capture provider is not supported: {self.requested_provider}"
        )
