from __future__ import annotations

import webbrowser
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, ClassVar
from urllib.parse import urlsplit, urlunsplit

from atlas.safety.risk import RiskLevel
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult

UrlOpener = Callable[[str], bool]


class BrowserTool(BaseTool):
    name: ClassVar[str] = "browser.open_url"
    description: ClassVar[str] = (
        "Open a validated http or https URL in the default browser. Use this for "
        "websites the user asks to open, including TikTok, Instagram, X/Twitter, "
        "Gmail, YouTube home, and Turkish requests like 'siteyi ac'."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.LOW
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": (
                    "Absolute URL with http or https scheme. Credentials, file URLs, "
                    "and unsafe whitespace are rejected. For 'TikTok ac', use "
                    "https://www.tiktok.com."
                ),
            }
        },
        "required": ["url"],
        "additionalProperties": False,
    }

    def __init__(self, opener: UrlOpener | None = None) -> None:
        self._opener = opener or webbrowser.open_new_tab

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        requested_url = str(args.get("url", "")).strip()
        validated_url, validation_error = self._validate_url(requested_url)
        if validation_error or validated_url is None:
            return ToolResult(
                success=False,
                message=_rejection_message(requested_url, validation_error),
                error=validation_error,
                data={
                    "tool_name": self.name,
                    "requested_url": requested_url,
                    "opened": False,
                    "policy": "http_https_default_browser_only",
                },
            )

        try:
            opened = self._opener(validated_url.url)
        except Exception as exc:
            return ToolResult(
                success=False,
                message="Tarayici acilamadi.",
                error=str(exc),
                data={
                    "tool_name": self.name,
                    "requested_url": requested_url,
                    "url": validated_url.url,
                    "scheme": validated_url.scheme,
                    "host": validated_url.host,
                    "opened": False,
                    "opener": "default_browser",
                },
            )

        if not opened:
            return ToolResult(
                success=False,
                message="Tarayici URL'yi kabul etmedi.",
                error="webbrowser.open_new_tab returned False.",
                data={
                    "tool_name": self.name,
                    "requested_url": requested_url,
                    "url": validated_url.url,
                    "scheme": validated_url.scheme,
                    "host": validated_url.host,
                    "opened": False,
                    "opener": "default_browser",
                },
            )

        display_host = validated_url.host
        return ToolResult(
            success=True,
            message=f"{display_host} tarayicida aciliyor.",
            data={
                "tool_name": self.name,
                "requested_url": requested_url,
                "url": validated_url.url,
                "scheme": validated_url.scheme,
                "host": validated_url.host,
                "opened": True,
                "opener": "default_browser",
                "policy": "http_https_default_browser_only",
            },
        )

    @staticmethod
    def _validate_url(url: str) -> tuple[ValidatedUrl | None, str | None]:
        if not url:
            return None, "URL is required."

        if any(ord(character) < 32 or ord(character) == 127 for character in url):
            return None, "URL contains unsafe control characters."

        if any(character.isspace() for character in url):
            return None, "URL contains unsafe whitespace."

        parsed = urlsplit(url)
        scheme = parsed.scheme.casefold()
        if scheme not in {"http", "https"}:
            return None, "Only http and https URLs are allowed."
        if not parsed.netloc:
            return None, "URL must include a host."
        if parsed.username or parsed.password:
            return None, "URLs with embedded credentials are not allowed."

        host = parsed.hostname
        if not host:
            return None, "URL must include a host."
        if any(ord(character) < 32 or character.isspace() for character in host):
            return None, "URL host contains unsafe characters."

        try:
            port = parsed.port
        except ValueError as exc:
            return None, str(exc)

        host = host.casefold()
        host_component = f"[{host}]" if ":" in host and not host.startswith("[") else host
        netloc = host_component if port is None else f"{host_component}:{port}"
        normalized_url = urlunsplit((scheme, netloc, parsed.path, parsed.query, parsed.fragment))
        return ValidatedUrl(url=normalized_url, scheme=scheme, host=host), None


@dataclass(frozen=True)
class ValidatedUrl:
    url: str
    scheme: str
    host: str


def _rejection_message(requested_url: str, error: str | None) -> str:
    """Return a short, natural rejection reason for spoken UX."""
    if not requested_url:
        return "Bir URL belirtmen gerekiyor."
    if error and "control characters" in error:
        return "URL guvenli olmayan karakterler iceriyor."
    if error and "whitespace" in error:
        return "URL bosluk iceriyor, gecersiz."
    if error and "credentials" in error:
        return "Kullanici bilgisi iceren URL'ler reddedilir."
    if error and "http" in error.lower():
        return "Sadece http ve https URL'ler destekleniyor."
    if error and "host" in error.lower():
        return "URL'de host bilgisi eksik."
    return "Gecersiz URL."
