from __future__ import annotations

from atlas.tools.browser import BrowserTool


def test_browser_tool_rejects_invalid_url() -> None:
    tool = BrowserTool(opener=lambda url: True)

    result = tool.run({"url": "example.com"})

    assert not result.success
    assert result.error == "Only http and https URLs are allowed."


def test_browser_tool_rejects_non_http_scheme() -> None:
    tool = BrowserTool(opener=lambda url: True)

    result = tool.run({"url": "file:///C:/Windows/System32"})

    assert not result.success
    assert result.error == "Only http and https URLs are allowed."


def test_browser_tool_accepts_http_and_https() -> None:
    opened: list[str] = []
    tool = BrowserTool(opener=lambda url: opened.append(url) or True)

    http_result = tool.run({"url": "http://example.com"})
    https_result = tool.run({"url": "https://example.com"})

    assert http_result.success
    assert https_result.success
    assert opened == ["http://example.com", "https://example.com"]


def test_browser_tool_rejects_credentials_and_unsafe_whitespace() -> None:
    tool = BrowserTool(opener=lambda url: True)

    credential_result = tool.run({"url": "https://user:secret@example.com"})
    whitespace_result = tool.run({"url": "https://example.com/a path"})

    assert not credential_result.success
    assert credential_result.error == "URLs with embedded credentials are not allowed."
    assert not whitespace_result.success
    assert whitespace_result.error == "URL contains unsafe whitespace."


def test_browser_tool_returns_audit_friendly_result_data() -> None:
    opened: list[str] = []
    tool = BrowserTool(opener=lambda url: opened.append(url) or True)

    result = tool.run({"url": "HTTPS://Example.COM/watch?v=1"})

    assert result.success
    assert opened == ["https://example.com/watch?v=1"]
    assert result.data["tool_name"] == "browser.open_url"
    assert result.data["host"] == "example.com"
    assert result.data["opened"] is True
    assert result.data["policy"] == "http_https_default_browser_only"
