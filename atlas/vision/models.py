from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from atlas.safety.masking import content_preview, sanitize_text


@dataclass(frozen=True)
class Bounds:
    x: int
    y: int
    width: int
    height: int

    def to_dict(self) -> dict[str, int]:
        return asdict(self)


@dataclass(frozen=True)
class ActiveWindowMetadata:
    title: str
    process_name: str
    bounds: Bounds
    monitor_id: str
    is_foreground: bool = True

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "title_preview": content_preview(self.title, limit=80),
            "process_name": sanitize_text(self.process_name),
            "bounds": self.bounds.to_dict(),
            "monitor_id": sanitize_text(self.monitor_id),
            "is_foreground": self.is_foreground,
        }


@dataclass(frozen=True)
class ScreenCaptureMetadata:
    width: int
    height: int
    monitor_id: str
    provider_name: str
    image_format: str = "metadata-only"
    byte_size: int = 0
    captured_at_utc: str = ""

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "width": self.width,
            "height": self.height,
            "monitor_id": sanitize_text(self.monitor_id),
            "provider_name": sanitize_text(self.provider_name),
            "image_format": sanitize_text(self.image_format),
            "byte_size": max(0, int(self.byte_size)),
            "captured_at_utc": sanitize_text(self.captured_at_utc),
            "frame_bytes_included": False,
        }


@dataclass(frozen=True)
class TextBlock:
    text: str
    bounds: Bounds
    confidence: float = 1.0
    source: str = "fake"

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "text_preview": content_preview(self.text, limit=96),
            "bounds": self.bounds.to_dict(),
            "confidence": max(0.0, min(1.0, float(self.confidence))),
            "source": sanitize_text(self.source),
        }


def utc_timestamp() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")
