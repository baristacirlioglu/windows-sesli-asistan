from __future__ import annotations

from dataclasses import dataclass

from atlas.app.lifecycle import AtlasState


@dataclass
class StatusModel:
    state: AtlasState
    message: str = ""
