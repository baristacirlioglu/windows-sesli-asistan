from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from typing import Any

from atlas.safety.masking import mask_sensitive_data, sanitize_text
from atlas.tools.base import BaseTool
from atlas.tools.schemas import ToolResult

logger = logging.getLogger(__name__)


class ToolRegistryError(Exception):
    pass


class UnknownToolError(ToolRegistryError):
    def __init__(self, tool_name: str) -> None:
        super().__init__(f"Unknown tool: {tool_name}")
        self.tool_name = tool_name


class DuplicateToolError(ToolRegistryError):
    def __init__(self, tool_name: str) -> None:
        super().__init__(f"Tool is already registered: {tool_name}")
        self.tool_name = tool_name


class ToolRegistry:
    def __init__(self, tools: Iterable[BaseTool] | None = None) -> None:
        self._tools: dict[str, BaseTool] = {}
        for tool in tools or ():
            self.register(tool)

    def register(self, tool: BaseTool) -> None:
        if tool.name in self._tools:
            raise DuplicateToolError(tool.name)
        self._tools[tool.name] = tool

    def get(self, tool_name: str) -> BaseTool:
        try:
            return self._tools[tool_name]
        except KeyError as exc:
            raise UnknownToolError(tool_name) from exc

    def list_tools(self) -> list[BaseTool]:
        return list(self._tools.values())

    def realtime_schemas(self) -> list[dict[str, Any]]:
        return [tool.realtime_schema() for tool in self.list_tools()]

    def execute(self, tool_name: str, args: Mapping[str, Any]) -> ToolResult:
        tool = self.get(tool_name)
        risk_level = tool.get_risk_level(args)
        safe_args = mask_sensitive_data(dict(args))
        logger.info(
            "tool_call_started",
            extra={"tool_name": tool.name, "risk_level": risk_level.value, "tool_args": safe_args},
        )

        try:
            result = tool.run(args)
        except Exception as exc:
            logger.exception(
                "tool_call_failed",
                extra={
                    "tool_name": tool.name,
                    "risk_level": risk_level.value,
                    "tool_args": safe_args,
                },
            )
            return ToolResult(
                success=False,
                message="Tool execution failed.",
                error=sanitize_text(str(exc)),
                data={"tool_name": tool.name},
            )

        safe_result_data = mask_sensitive_data(result.data)
        result.data = safe_result_data if isinstance(safe_result_data, dict) else {}
        result.message = sanitize_text(result.message)
        if result.error:
            result.error = sanitize_text(result.error)

        if result.success:
            logger.info(
                "tool_call_succeeded",
                extra={
                    "tool_name": tool.name,
                    "risk_level": risk_level.value,
                    "tool_args": safe_args,
                },
            )
        else:
            logger.warning(
                "tool_call_failed",
                extra={
                    "tool_name": tool.name,
                    "risk_level": risk_level.value,
                    "tool_args": safe_args,
                    "error": sanitize_text(result.error) if result.error else None,
                },
            )
        return result
