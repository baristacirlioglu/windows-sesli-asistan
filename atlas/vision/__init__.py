"""Screen context primitives for Atlas vision features."""

from atlas.vision.context import (
    ScreenContextObserver,
    ScreenContextSettings,
    ScreenObservation,
    build_screen_context_observer_from_config,
)
from atlas.vision.models import (
    AccessibilityElement,
    ActiveWindowMetadata,
    Bounds,
    ElementCandidate,
    ElementQuery,
    PrivacyMetadata,
    ScreenCaptureMetadata,
    ScreenScene,
    SourceAvailability,
    TextBlock,
)

__all__ = [
    "AccessibilityElement",
    "ActiveWindowMetadata",
    "Bounds",
    "ElementCandidate",
    "ElementQuery",
    "PrivacyMetadata",
    "ScreenCaptureMetadata",
    "ScreenContextObserver",
    "ScreenContextSettings",
    "ScreenObservation",
    "ScreenScene",
    "SourceAvailability",
    "TextBlock",
    "build_screen_context_observer_from_config",
]
