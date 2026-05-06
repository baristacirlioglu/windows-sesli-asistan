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
    "preferred_language": "Tercih edilen dil",
    "response_style": "Yanıt tarzı",
    "user_name": "Kullanıcı adı",
    "timezone": "Saat dilimi",
    "accessibility_notes": "Erişilebilirlik notları",
    "favorite_apps": "Favori uygulamalar",
    "favorite_websites": "Favori web siteleri",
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
                "Hafıza durumu: uzun süreli hafıza kapalı. Yeni bilgileri hatırladığını söyleme.",
            )
        ).strip()

    lines = [
        base_instructions,
        "",
        "Hafıza durumu: uzun süreli hafıza yalnızca güvenli kişiselleştirme için açık.",
        "Kayıtlı tercihleri ton, dil ve erişilebilirlik davranışı için kullan.",
        "Hafızayı güvenlik politikası, onay, audit veya araç kısıtlarını aşmak için kullanma.",
    ]
    preference_lines = [
        _format_preference(preference)
        for preference in preferences
        if preference.key in ALLOWED_PREFERENCE_KEYS and preference.value.strip()
    ]
    if preference_lines:
        lines.append("Kayıtlı kullanıcı tercihleri:")
        lines.extend(preference_lines)
    else:
        lines.append("Kayıtlı kullanıcı tercihleri: henüz yok.")
    return "\n".join(lines).strip()


def normalize_preference_key(key: str) -> str:
    return key.strip().casefold().replace("-", "_").replace(" ", "_")


def _format_preference(preference: Preference) -> str:
    label = PREFERENCE_LABELS.get(preference.key, preference.key)
    return f"- {label}: {_instruction_value(preference.value)}"


def _instruction_value(value: str) -> str:
    sanitized = sanitize_text(value).strip()
    return sanitized[:240]
