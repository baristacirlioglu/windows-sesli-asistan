from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from atlas.vision.models import ActiveWindowMetadata, Bounds


class WindowMetadataProvider(Protocol):
    provider_name: str

    def active_window(self) -> ActiveWindowMetadata:
        raise NotImplementedError


def _default_fake_window() -> ActiveWindowMetadata:
    return ActiveWindowMetadata(
        title="Atlas Fake Window",
        process_name="atlas-fake.exe",
        bounds=Bounds(x=20, y=30, width=1280, height=720),
        monitor_id="monitor-1",
        is_foreground=True,
    )


@dataclass
class FakeWindowMetadataProvider:
    window: ActiveWindowMetadata = field(default_factory=_default_fake_window)
    provider_name: str = "fake"
    calls: int = 0

    def active_window(self) -> ActiveWindowMetadata:
        self.calls += 1
        return self.window
