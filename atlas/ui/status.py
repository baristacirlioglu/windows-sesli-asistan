from __future__ import annotations

from dataclasses import dataclass

from atlas.app.lifecycle import AtlasState


@dataclass
class StatusModel:
    state: AtlasState
    message: str = ""
    pending_confirmation_count: int = 0
    audit_enabled: bool = True
    memory_enabled: bool = True
    memory_path: str | None = None
