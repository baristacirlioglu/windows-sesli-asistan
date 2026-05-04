from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Preference:
    key: str
    value: str


class Preferences:
    def __init__(self) -> None:
        self._values: dict[str, str] = {}

    def set(self, key: str, value: str) -> None:
        self._values[key] = value

    def get(self, key: str, default: str | None = None) -> str | None:
        return self._values.get(key, default)

    def list_all(self) -> list[Preference]:
        return [Preference(key=key, value=value) for key, value in self._values.items()]
