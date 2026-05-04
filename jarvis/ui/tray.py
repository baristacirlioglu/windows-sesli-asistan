from __future__ import annotations

from dataclasses import dataclass


@dataclass
class TrayApp:
    running: bool = False

    def start(self) -> None:
        # TODO: Add Windows tray integration in a later branch.
        self.running = True

    def stop(self) -> None:
        self.running = False
