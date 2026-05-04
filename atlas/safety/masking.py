from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

MASKED_VALUE = "[REDACTED]"
CONTENT_PREVIEW_LIMIT = 32

_SENSITIVE_KEYS = {
    "api_key",
    "apikey",
    "access_token",
    "refresh_token",
    "token",
    "secret",
    "client_secret",
    "password",
    "passwd",
    "pwd",
    "credential",
    "credentials",
    "authorization",
    "auth_header",
    "cookie",
}
_CONTENT_KEYS = {"message", "text", "body", "content", "command"}
_ARGUMENT_KEYS = {"arguments", "args"}
_URL_QUERY_CONTENT_KEYS = {"message", "text", "body", "content"}

_OPENAI_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b")
_BEARER_RE = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}")
_ASSIGNMENT_SECRET_RE = re.compile(
    r"(?i)\b(api[_-]?key|token|secret|password|passwd|pwd)\s*[:=]\s*([^\s;&]+)"
)


def mask_sensitive_data(value: Any) -> Any:
    return _mask_value(value, key=None)


def sanitize_text(value: str) -> str:
    sanitized = _OPENAI_KEY_RE.sub(MASKED_VALUE, value)
    sanitized = _BEARER_RE.sub(f"Bearer {MASKED_VALUE}", sanitized)
    return _ASSIGNMENT_SECRET_RE.sub(lambda match: f"{match.group(1)}={MASKED_VALUE}", sanitized)


def content_preview(value: str, *, limit: int = CONTENT_PREVIEW_LIMIT) -> dict[str, Any]:
    sanitized = sanitize_text(value)
    truncated = len(sanitized) > limit
    preview = sanitized[:limit]
    if truncated:
        preview = f"{preview}..."
    return {
        "preview": preview,
        "length": len(value),
        "truncated": truncated,
    }


def preview_text(value: str, *, limit: int = CONTENT_PREVIEW_LIMIT) -> str:
    preview = content_preview(value, limit=limit)
    return str(preview["preview"])


def _mask_value(value: Any, *, key: str | None) -> Any:
    if key and _is_sensitive_key(key):
        return MASKED_VALUE

    if isinstance(value, Mapping):
        return {
            str(item_key): _mask_value(item_value, key=str(item_key))
            for item_key, item_value in value.items()
        }

    if isinstance(value, list):
        return [_mask_value(item, key=None) for item in value]

    if isinstance(value, tuple):
        return [_mask_value(item, key=None) for item in value]

    if isinstance(value, str):
        if key and _normalize_key(key) in _ARGUMENT_KEYS:
            return _mask_arguments_string(value)
        if key and _is_url_key(key):
            return _sanitize_url(value)
        if key and _is_content_key(key):
            return content_preview(value)
        return sanitize_text(value)

    return value


def _mask_arguments_string(value: str) -> Any:
    try:
        decoded = json.loads(value)
    except json.JSONDecodeError:
        return content_preview(value)
    return mask_sensitive_data(decoded)


def _is_sensitive_key(key: str) -> bool:
    normalized = _normalize_key(key)
    return (
        normalized in _SENSITIVE_KEYS
        or normalized.endswith("_token")
        or normalized.endswith("_secret")
        or normalized.endswith("_password")
        or normalized.endswith("_api_key")
    )


def _is_content_key(key: str) -> bool:
    normalized = _normalize_key(key)
    return normalized in _CONTENT_KEYS


def _is_url_key(key: str) -> bool:
    normalized = _normalize_key(key)
    return normalized == "url" or normalized.endswith("_url")


def _normalize_key(key: str) -> str:
    return key.strip().casefold().replace("-", "_")


def _sanitize_url(value: str) -> str:
    sanitized = sanitize_text(value)
    try:
        parts = urlsplit(sanitized)
    except ValueError:
        return sanitized

    if not parts.query:
        return sanitized

    safe_query: list[tuple[str, str]] = []
    for query_key, query_value in parse_qsl(parts.query, keep_blank_values=True):
        if _is_sensitive_key(query_key):
            safe_query.append((query_key, MASKED_VALUE))
        elif _normalize_key(query_key) in _URL_QUERY_CONTENT_KEYS:
            preview = content_preview(query_value)
            safe_query.append((query_key, f"[CONTENT length={preview['length']}]"))
        else:
            safe_query.append((query_key, sanitize_text(query_value)))

    return urlunsplit(
        (
            parts.scheme,
            parts.netloc,
            parts.path,
            urlencode(safe_query),
            parts.fragment,
        )
    )
