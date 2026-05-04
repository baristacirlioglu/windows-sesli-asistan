from __future__ import annotations

from dataclasses import dataclass

from jarvis.app.lifecycle import JarvisState


@dataclass
class StatusModel:
    state: JarvisState
    message: str = ""
