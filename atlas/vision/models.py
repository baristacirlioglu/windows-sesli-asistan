from __future__ import annotations

from dataclasses import asdict, dataclass, field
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


@dataclass(frozen=True)
class AccessibilityElement:
    role: str
    name: str
    value: str
    bounds: Bounds
    enabled: bool = True
    focused: bool = False
    element_id: str = ""
    source: str = "fake"

    def searchable_text(self) -> tuple[str, ...]:
        return tuple(value for value in (self.name, self.value) if value)

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "element_id": sanitize_text(self.element_id),
            "role": sanitize_text(self.role),
            "name_preview": content_preview(self.name, limit=96),
            "value_preview": content_preview(self.value, limit=96),
            "bounds": self.bounds.to_dict(),
            "enabled": self.enabled,
            "focused": self.focused,
            "source": sanitize_text(self.source),
        }


@dataclass(frozen=True)
class SourceAvailability:
    screen_context_enabled: bool
    screen_context_paused: bool
    capture_provider: str
    screenshot_metadata_available: bool
    ocr_provider: str
    ocr_available: bool
    accessibility_provider: str
    accessibility_enabled: bool
    accessibility_available: bool
    provider_available: bool = True

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "screen_context": {
                "enabled": self.screen_context_enabled,
                "paused": self.screen_context_paused,
            },
            "screenshot": {
                "provider": sanitize_text(self.capture_provider),
                "metadata_available": self.screenshot_metadata_available,
                "full_frame_available": False,
            },
            "ocr": {
                "provider": sanitize_text(self.ocr_provider),
                "available": self.ocr_available,
            },
            "accessibility": {
                "provider": sanitize_text(self.accessibility_provider),
                "enabled": self.accessibility_enabled,
                "available": self.accessibility_available,
            },
            "provider_available": self.provider_available,
        }


@dataclass(frozen=True)
class PrivacyMetadata:
    masked: bool = True
    full_screenshot_included: bool = False
    full_screenshot_dumped: bool = False
    persistent_recording: bool = False
    real_desktop_mutation: bool = False

    def to_safe_dict(self) -> dict[str, bool]:
        return {
            "masked": self.masked,
            "full_screenshot_included": self.full_screenshot_included,
            "full_screenshot_dumped": self.full_screenshot_dumped,
            "persistent_recording": self.persistent_recording,
            "real_desktop_mutation": self.real_desktop_mutation,
        }


@dataclass(frozen=True)
class ScreenScene:
    enabled: bool
    paused: bool
    inspect_attempted: bool
    capture_provider: str
    observe_interval_ms: int
    active_window: ActiveWindowMetadata | None = None
    screenshot: ScreenCaptureMetadata | None = None
    text_blocks: tuple[TextBlock, ...] = field(default_factory=tuple)
    accessibility_elements: tuple[AccessibilityElement, ...] = field(default_factory=tuple)
    source_availability: SourceAvailability | None = None
    privacy: PrivacyMetadata = field(default_factory=PrivacyMetadata)
    error: str | None = None

    def to_tool_data(
        self,
        *,
        max_text_blocks: int,
        max_accessibility_elements: int,
    ) -> dict[str, Any]:
        text_blocks = tuple(self.text_blocks[: max(0, max_text_blocks)])
        accessibility_elements = tuple(
            self.accessibility_elements[: max(0, max_accessibility_elements)]
        )
        source_availability = self.source_availability or SourceAvailability(
            screen_context_enabled=self.enabled,
            screen_context_paused=self.paused,
            capture_provider=self.capture_provider,
            screenshot_metadata_available=self.screenshot is not None,
            ocr_provider="fake",
            ocr_available=bool(self.text_blocks),
            accessibility_provider="fake",
            accessibility_enabled=False,
            accessibility_available=False,
            provider_available=False,
        )
        return {
            "screen_context_enabled": self.enabled,
            "screen_context_paused": self.paused,
            "screen_context_state": _indicator_state(enabled=self.enabled, paused=self.paused),
            "runtime_state": _runtime_state(enabled=self.enabled, paused=self.paused),
            "inspect_attempted": self.inspect_attempted,
            "capture_provider": sanitize_text(self.capture_provider),
            "observe_interval_ms": self.observe_interval_ms,
            "active_window": self.active_window.to_safe_dict() if self.active_window else None,
            "screenshot": {
                "captured": self.screenshot is not None,
                "metadata": self.screenshot.to_safe_dict() if self.screenshot else None,
                "full_frame_included": False,
                "persistent_recording": False,
            },
            "text_blocks": [block.to_safe_dict() for block in text_blocks],
            "text_block_count": len(self.text_blocks),
            "accessibility_elements": [
                element.to_safe_dict() for element in accessibility_elements
            ],
            "accessibility_element_count": len(self.accessibility_elements),
            "accessibility_summary": _accessibility_summary(accessibility_elements),
            "source_availability": source_availability.to_safe_dict(),
            "privacy": self.privacy.to_safe_dict(),
            "error": sanitize_text(self.error) if self.error else None,
        }


@dataclass(frozen=True)
class ElementQuery:
    query: str = ""
    role: str = ""
    limit: int = 5

    @property
    def has_targeting(self) -> bool:
        return bool(self.query.strip() or self.role.strip())


@dataclass(frozen=True)
class ElementCandidate:
    query: str
    role: str
    confidence: float
    source: str
    bounds: Bounds
    label: str = ""
    element_id: str = ""
    enabled: bool = True
    focused: bool = False
    provider_source: str = ""
    match_type: str = ""

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "query": sanitize_text(self.query),
            "role": sanitize_text(self.role),
            "confidence": max(0.0, min(1.0, float(self.confidence))),
            "source": sanitize_text(self.source),
            "bounds": self.bounds.to_dict(),
            "label_preview": content_preview(self.label, limit=96),
            "element_id": sanitize_text(self.element_id),
            "enabled": self.enabled,
            "focused": self.focused,
            "provider_source": sanitize_text(self.provider_source),
            "match_type": sanitize_text(self.match_type),
        }


def utc_timestamp() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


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


def _accessibility_summary(
    elements: tuple[AccessibilityElement, ...],
) -> dict[str, Any]:
    roles: dict[str, int] = {}
    enabled_count = 0
    focused_count = 0
    for element in elements:
        role = sanitize_text(element.role or "unknown")
        roles[role] = roles.get(role, 0) + 1
        if element.enabled:
            enabled_count += 1
        if element.focused:
            focused_count += 1
    return {
        "returned_element_count": len(elements),
        "roles": roles,
        "enabled_count": enabled_count,
        "focused_count": focused_count,
    }
