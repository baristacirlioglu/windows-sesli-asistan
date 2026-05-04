from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class JarvisConfig:
    openai_api_key: str | None
    model: str
    wake_word: str
    wake_word_provider: str
    wake_word_cooldown_seconds: float
    wake_word_confidence_threshold: float
    log_level: str
    confirm_high_risk: bool


def load_config(env_file: str | Path | None = None) -> JarvisConfig:
    env_path = Path(env_file) if env_file else Path.cwd() / ".env"
    file_values = _read_dotenv(env_path)

    config = JarvisConfig(
        openai_api_key=_get_value("OPENAI_API_KEY", file_values) or None,
        model=_get_value("JARVIS_MODEL", file_values) or "gpt-realtime",
        wake_word=_get_value("JARVIS_WAKE_WORD", file_values) or "hey jarvis",
        wake_word_provider=_get_value("JARVIS_WAKE_WORD_PROVIDER", file_values) or "mock",
        wake_word_cooldown_seconds=_parse_float(
            _get_value("JARVIS_WAKE_WORD_COOLDOWN_SECONDS", file_values),
            default=2.0,
        ),
        wake_word_confidence_threshold=_parse_float(
            _get_value("JARVIS_WAKE_WORD_CONFIDENCE_THRESHOLD", file_values),
            default=0.5,
        ),
        log_level=(_get_value("JARVIS_LOG_LEVEL", file_values) or "INFO").upper(),
        confirm_high_risk=_parse_bool(
            _get_value("JARVIS_CONFIRM_HIGH_RISK", file_values),
            default=True,
        ),
    )

    if not config.openai_api_key:
        logger.warning("OPENAI_API_KEY is not set. Realtime adapter will stay in skeleton mode.")

    return config


def _get_value(key: str, file_values: dict[str, str]) -> str:
    return os.getenv(key, file_values.get(key, "")).strip()


def _read_dotenv(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}

    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().casefold() in {"1", "true", "yes", "y", "on"}


def _parse_float(value: str | None, default: float) -> float:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except ValueError:
        logger.warning("invalid_float_config_value", extra={"value": value, "default": default})
        return default
