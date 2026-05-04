from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any, ClassVar

from jarvis.safety.risk import RiskLevel
from jarvis.tools.schemas import ToolResult


class BaseTool(ABC):
    name: ClassVar[str]
    description: ClassVar[str]
    risk_level: ClassVar[RiskLevel]
    input_schema: ClassVar[dict[str, Any]]

    def get_risk_level(self, args: Mapping[str, Any] | None = None) -> RiskLevel:
        _ = args
        return self.risk_level

    def realtime_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "name": self.name,
            "description": self.description,
            "parameters": self.input_schema,
        }

    @abstractmethod
    def run(self, args: Mapping[str, Any]) -> ToolResult:
        raise NotImplementedError
