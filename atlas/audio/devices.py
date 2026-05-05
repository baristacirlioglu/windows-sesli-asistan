from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

logger = logging.getLogger(__name__)


class AudioDeviceDirection(StrEnum):
    INPUT = "input"
    OUTPUT = "output"


@dataclass(frozen=True)
class AudioDeviceViewModel:
    device_id: str
    name: str
    direction: AudioDeviceDirection
    max_input_channels: int = 0
    max_output_channels: int = 0
    host_api: str | None = None
    is_default: bool = False
    native_index: int | None = None


@dataclass(frozen=True)
class AudioDeviceCatalog:
    input_devices: tuple[AudioDeviceViewModel, ...] = field(default_factory=tuple)
    output_devices: tuple[AudioDeviceViewModel, ...] = field(default_factory=tuple)
    error: str | None = None

    @property
    def all_devices(self) -> tuple[AudioDeviceViewModel, ...]:
        return self.input_devices + self.output_devices


class AudioDeviceEnumerator(Protocol):
    def list_devices(self) -> AudioDeviceCatalog:
        raise NotImplementedError


class HeadlessAudioDeviceEnumerator:
    def __init__(self, catalog: AudioDeviceCatalog | None = None) -> None:
        self.catalog = catalog or AudioDeviceCatalog(
            input_devices=(
                AudioDeviceViewModel(
                    device_id="",
                    name="System default input",
                    direction=AudioDeviceDirection.INPUT,
                    max_input_channels=1,
                    is_default=True,
                ),
            ),
            output_devices=(
                AudioDeviceViewModel(
                    device_id="",
                    name="System default output",
                    direction=AudioDeviceDirection.OUTPUT,
                    max_output_channels=2,
                    is_default=True,
                ),
            ),
        )

    def list_devices(self) -> AudioDeviceCatalog:
        return self.catalog


class SoundDeviceAudioDeviceEnumerator:
    def list_devices(self) -> AudioDeviceCatalog:
        try:
            import sounddevice as sd
        except ImportError:
            return AudioDeviceCatalog(error="sounddevice is not installed")

        try:
            raw_devices = sd.query_devices()
            host_api_names = _host_api_names(sd)
            default_input, default_output = _default_device_indexes(sd)
        except Exception as exc:
            logger.warning("audio_device_enumeration_failed", extra={"error": str(exc)})
            return AudioDeviceCatalog(error="audio device enumeration failed")

        input_devices: list[AudioDeviceViewModel] = []
        output_devices: list[AudioDeviceViewModel] = []
        for index, raw_device in enumerate(raw_devices):
            device = dict(raw_device)
            name = str(device.get("name") or f"Audio device {index}").strip()
            host_api = _host_api_name(device.get("hostapi"), host_api_names)
            max_input_channels = int(device.get("max_input_channels") or 0)
            max_output_channels = int(device.get("max_output_channels") or 0)
            if max_input_channels > 0:
                input_devices.append(
                    AudioDeviceViewModel(
                        device_id=name,
                        name=name,
                        direction=AudioDeviceDirection.INPUT,
                        max_input_channels=max_input_channels,
                        host_api=host_api,
                        is_default=index == default_input,
                        native_index=index,
                    )
                )
            if max_output_channels > 0:
                output_devices.append(
                    AudioDeviceViewModel(
                        device_id=name,
                        name=name,
                        direction=AudioDeviceDirection.OUTPUT,
                        max_output_channels=max_output_channels,
                        host_api=host_api,
                        is_default=index == default_output,
                        native_index=index,
                    )
                )

        return AudioDeviceCatalog(
            input_devices=tuple(input_devices),
            output_devices=tuple(output_devices),
        )


def _host_api_names(sd: object) -> dict[int, str]:
    try:
        return {
            index: str(host_api.get("name"))
            for index, host_api in enumerate(sd.query_hostapis())
            if isinstance(host_api, dict) and host_api.get("name")
        }
    except Exception:
        return {}


def _host_api_name(value: object, host_api_names: dict[int, str]) -> str | None:
    try:
        index = int(value)
    except (TypeError, ValueError):
        return None
    return host_api_names.get(index)


def _default_device_indexes(sd: object) -> tuple[int | None, int | None]:
    default_device = getattr(sd, "default", None)
    value = getattr(default_device, "device", None)
    if not isinstance(value, list | tuple) or len(value) < 2:
        return None, None
    return _optional_int(value[0]), _optional_int(value[1])


def _optional_int(value: object) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None
