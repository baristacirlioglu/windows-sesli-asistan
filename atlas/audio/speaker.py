from __future__ import annotations

from typing import Protocol


class SpeakerOutput(Protocol):
    def speak(self, text: str) -> None:
        raise NotImplementedError


class PlaceholderSpeaker:
    def speak(self, text: str) -> None:
        _ = text
