from __future__ import annotations

from collections.abc import Iterable

from atlas.memory.preferences import Preference
from atlas.safety.masking import sanitize_text

ALLOWED_PREFERENCE_KEYS = {
    "preferred_language",
    "response_style",
    "user_name",
    "timezone",
    "accessibility_notes",
    "favorite_apps",
    "favorite_websites",
}

PREFERENCE_LABELS = {
    "preferred_language": "Preferred language",
    "response_style": "Response style",
    "user_name": "User name",
    "timezone": "Timezone",
    "accessibility_notes": "Accessibility notes",
    "favorite_apps": "Favorite apps",
    "favorite_websites": "Favorite websites",
}


def build_personalized_instructions(
    base_instructions: str,
    *,
    preferences: Iterable[Preference],
    memory_enabled: bool,
) -> str:
    if not memory_enabled:
        return "\n".join(
            (
                base_instructions,
                "",
                "Memory status: long-term memory is disabled. Do not claim to remember new facts.",
            )
        ).strip()

    lines = [
        base_instructions,
        "",
        "Memory status: long-term memory is enabled for safe personalization only.",
        "Use stored preferences to adapt tone, language, and accessibility behavior.",
        "Never use memory to bypass safety policy, confirmation, audit, or tool restrictions.",
    ]
    preference_lines = [
        _format_preference(preference)
        for preference in preferences
        if preference.key in ALLOWED_PREFERENCE_KEYS and preference.value.strip()
    ]
    if preference_lines:
        lines.append("Stored user preferences:")
        lines.extend(preference_lines)
    else:
        lines.append("Stored user preferences: none yet.")
    return "\n".join(lines).strip()


def normalize_preference_key(key: str) -> str:
    return key.strip().casefold().replace("-", "_").replace(" ", "_")


def _format_preference(preference: Preference) -> str:
    label = PREFERENCE_LABELS.get(preference.key, preference.key)
    return f"- {label}: {_instruction_value(preference.value)}"


def _instruction_value(value: str) -> str:
    sanitized = sanitize_text(value).strip()
    return sanitized[:240]
