from __future__ import annotations

from jarvis.tools.browser import BrowserTool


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
