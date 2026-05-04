from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol


class WakeWordDetector(Protocol):
    def start(self) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError


@dataclass
class PlaceholderWakeWordDetector:
    wake_word: str
    on_detected: Callable[[], None] | None = None
    running: bool = False

    def start(self) -> None:
        self.running = True

    def stop(self) -> None:
        self.running = False

    def simulate_detection(self) -> None:
        if self.running and self.on_detected:
            self.on_detected()
