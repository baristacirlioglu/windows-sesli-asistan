from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from jarvis.safety.risk import RiskLevel
from jarvis.tools.base import BaseTool
from jarvis.tools.schemas import ToolResult


class FileSystemTool(BaseTool):
    name: ClassVar[str] = "filesystem.open_folder"
    description: ClassVar[str] = (
        "Placeholder for opening a folder. Destructive file actions are not implemented."
    )
    risk_level: ClassVar[RiskLevel] = RiskLevel.MEDIUM
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Folder path to open in a future implementation.",
            }
        },
        "required": ["path"],
        "additionalProperties": False,
    }

    def run(self, args: Mapping[str, Any]) -> ToolResult:
        path = str(args.get("path", "")).strip()
        if not path:
            return ToolResult(
                success=False, message="Folder path is required.", error="Missing path."
            )

        return ToolResult(
            success=True,
            message="Folder open placeholder accepted. No filesystem action was performed.",
            data={"path": path, "implemented": False},
        )
