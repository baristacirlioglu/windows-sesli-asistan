from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from atlas.safety.masking import mask_sensitive_data, sanitize_text


@dataclass
class ToolResult:
    success: bool
    message: str
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    pending_confirmation_id: str | None = None

    def to_dict(self, *, include_sensitive: bool = False) -> dict[str, Any]:
        data = self.data if include_sensitive else mask_sensitive_data(self.data)
        return {
            "success": self.success,
            "message": self.message if include_sensitive else sanitize_text(self.message),
            "data": data,
            "error": self.error
            if include_sensitive or self.error is None
            else sanitize_text(self.error),
            "pending_confirmation_id": self.pending_confirmation_id,
        }
