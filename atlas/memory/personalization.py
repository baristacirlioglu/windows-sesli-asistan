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
    "preferred_language": "Dil",
    "response_style": "Yanit tarzi",
    "user_name": "Kullanici adi",
    "timezone": "Saat dilimi",
    "accessibility_notes": "Erisilebilirlik notu",
    "favorite_apps": "Favori uygulamalar",
    "favorite_websites": "Favori web siteleri",
}
MAX_INSTRUCTION_PREFERENCES = 4
MAX_INSTRUCTION_VALUE_CHARS = 160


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
                "Memory: kapali. Yeni bilgileri hatirladigini soyleme.",
            )
        ).strip()

    lines = [
        base_instructions,
        "",
        "Memory: acik; yalnizca kisa ve guvenli kisisellestirme icin kullan.",
        (
            "Hafizayi guvenlik politikasini, onayi, audit'i veya arac kisitlarini "
            "asmak icin kullanma."
        ),
    ]
    preference_lines = [
        _format_preference(preference)
        for preference in preferences
        if preference.key in ALLOWED_PREFERENCE_KEYS and preference.value.strip()
    ][:MAX_INSTRUCTION_PREFERENCES]
    if preference_lines:
        lines.append("Kisa kullanici tercihleri:")
        lines.extend(preference_lines)
    else:
        lines.append("Kisa kullanici tercihleri: henuz yok.")
    return "\n".join(lines).strip()


def normalize_preference_key(key: str) -> str:
    return key.strip().casefold().replace("-", "_").replace(" ", "_")


def _format_preference(preference: Preference) -> str:
    label = PREFERENCE_LABELS.get(preference.key, preference.key)
    return f"- {label}: {_instruction_value(preference.value)}"


def _instruction_value(value: str) -> str:
    sanitized = sanitize_text(value).strip()
    return sanitized[:MAX_INSTRUCTION_VALUE_CHARS]
