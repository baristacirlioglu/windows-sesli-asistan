from __future__ import annotations

import importlib.util
import json
import logging
import os
import subprocess
import tempfile
import threading
import time
from array import array
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from atlas.app.config import AtlasConfig
from atlas.app.lifecycle import AtlasLifecycle
from atlas.audio.microphone import AudioFrame, MicrophoneInput, SoundDeviceMicrophoneInput

logger = logging.getLogger(__name__)

WakeWordCallback = Callable[["WakeWordEvent"], None]
OpenWakeWordModelFactory = Callable[..., Any]
OPENWAKEWORD_SAMPLE_RATE = 16000
OPENWAKEWORD_CHANNELS = 1
OPENWAKEWORD_SAMPLE_WIDTH = 2
OPENWAKEWORD_FRAME_DURATION_MS = 80


@dataclass(frozen=True)
class WakeWordSetupStatus:
    provider: str
    active_provider: str
    ready_for_real_mode: bool
    mock_fallback_allowed: bool
    mock_fallback_active: bool
    user_message: str
    setup_hint: str
    model_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class WakeWordEvent:
    phrase: str
    confidence: float
    timestamp: datetime
    provider: str
    raw_payload: dict[str, Any] | None = None


class WakeWordProvider(Protocol):
    @property
    def is_running(self) -> bool:
        raise NotImplementedError

    def start(self) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def listen(self, callback: WakeWordCallback) -> None:
        raise NotImplementedError


class WakeWordProviderError(RuntimeError):
    pass


@dataclass
class MockWakeWordProvider:
    wake_word: str = "hey atlas"
    provider_name: str = "mock"
    _callback: WakeWordCallback | None = field(default=None, init=False, repr=False)
    _running: bool = field(default=False, init=False, repr=False)

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        self._running = True
        logger.info("mock_wake_word_provider_started", extra={"wake_word": self.wake_word})

    def stop(self) -> None:
        self._running = False
        logger.info("mock_wake_word_provider_stopped")

    def listen(self, callback: WakeWordCallback) -> None:
        self._callback = callback

    def trigger(
        self,
        phrase: str | None = None,
        confidence: float = 1.0,
        raw_payload: dict[str, Any] | None = None,
    ) -> WakeWordEvent | None:
        if not self._running:
            logger.debug("mock_wake_word_trigger_ignored_provider_not_running")
            return None

        event = WakeWordEvent(
            phrase=phrase or self.wake_word,
            confidence=confidence,
            timestamp=datetime.now(UTC),
            provider=self.provider_name,
            raw_payload=raw_payload,
        )
        logger.info(
            "mock_wake_word_triggered",
            extra={"phrase": event.phrase, "confidence": event.confidence},
        )
        if self._callback:
            self._callback(event)
        return event


class FallbackWakeWordProvider:
    def __init__(
        self,
        primary: WakeWordProvider,
        fallback: MockWakeWordProvider,
        *,
        provider_name: str = "fallback",
    ) -> None:
        self.primary = primary
        self.fallback = fallback
        self._provider_name = provider_name
        self._callback: WakeWordCallback | None = None
        self._active_provider: WakeWordProvider | None = None

    @property
    def is_running(self) -> bool:
        return bool(self._active_provider and self._active_provider.is_running)

    @property
    def provider_name(self) -> str:
        active_provider_name = getattr(self._active_provider, "provider_name", None)
        return str(active_provider_name or self._provider_name)

    def start(self) -> None:
        self.primary.listen(self._handle_event)
        self.fallback.listen(self._handle_event)

        try:
            self.primary.start()
        except Exception:
            logger.exception(
                "wake_word_primary_provider_start_failed",
                extra={"provider": getattr(self.primary, "provider_name", "unknown")},
            )

        if self.primary.is_running:
            self._active_provider = self.primary
            logger.info(
                "wake_word_primary_provider_started",
                extra={"provider": getattr(self.primary, "provider_name", "unknown")},
            )
            return

        logger.warning(
            "wake_word_provider_falling_back_to_mock",
            extra={"provider": getattr(self.primary, "provider_name", "unknown")},
        )
        self.fallback.start()
        self._active_provider = self.fallback if self.fallback.is_running else None

    def stop(self) -> None:
        for provider in (self.primary, self.fallback):
            if provider.is_running:
                provider.stop()
        self._active_provider = None

    def listen(self, callback: WakeWordCallback) -> None:
        self._callback = callback
        self.primary.listen(self._handle_event)
        self.fallback.listen(self._handle_event)

    def trigger(
        self,
        phrase: str | None = None,
        confidence: float = 1.0,
        raw_payload: dict[str, Any] | None = None,
    ) -> WakeWordEvent | None:
        if self._active_provider is not self.fallback:
            logger.debug("fallback_wake_word_trigger_ignored_primary_active")
            return None
        return self.fallback.trigger(phrase, confidence, raw_payload)

    def _handle_event(self, event: WakeWordEvent) -> None:
        if self._callback:
            self._callback(event)


class OptionalOpenWakeWordProvider:
    provider_name = "openwakeword"

    def __init__(
        self,
        wake_word: str,
        *,
        model_path: str | Path | None = None,
        inference_threshold: float = 0.5,
        inference_framework: str = "onnx",
        microphone: MicrophoneInput | None = None,
        model_factory: OpenWakeWordModelFactory | None = None,
        input_device: str | None = None,
        buffer_frames: int = 50,
        auto_listen: bool = True,
        idle_sleep_seconds: float = 0.01,
    ) -> None:
        self.wake_word = wake_word
        self.model_path = Path(model_path).expanduser() if model_path else None
        self.inference_threshold = inference_threshold
        self.inference_framework = inference_framework.casefold()
        self.microphone = microphone
        self._model_factory = model_factory
        self.input_device = input_device
        self.buffer_frames = buffer_frames
        self.auto_listen = auto_listen
        self.idle_sleep_seconds = idle_sleep_seconds
        self._callback: WakeWordCallback | None = None
        self._running = False
        self._model: Any | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._available = model_factory is not None or _is_openwakeword_installed()

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_available(self) -> bool:
        return self._available

    def start(self) -> None:
        if not self._available:
            raise WakeWordProviderError("openwakeword package is not installed.")

        if self.model_path is None:
            raise WakeWordProviderError("ATLAS_WAKE_WORD_MODEL_PATH is required.")

        if not self.model_path.exists():
            raise WakeWordProviderError(f"Wake word model does not exist: {self.model_path}")

        if self.inference_framework not in {"onnx", "tflite"}:
            raise WakeWordProviderError(
                f"Unsupported openWakeWord inference framework: {self.inference_framework}"
            )

        if self._running:
            return

        try:
            self._model = self._model or self._load_model()
            self.microphone = self.microphone or SoundDeviceMicrophoneInput(
                sample_rate=OPENWAKEWORD_SAMPLE_RATE,
                channels=OPENWAKEWORD_CHANNELS,
                sample_width=OPENWAKEWORD_SAMPLE_WIDTH,
                frame_duration_ms=OPENWAKEWORD_FRAME_DURATION_MS,
                device=self.input_device,
                buffer_frames=self.buffer_frames,
            )
            self.microphone.start()
        except Exception as exc:
            self._running = False
            if self.microphone and self.microphone.is_running:
                self.microphone.stop()
            raise WakeWordProviderError("Could not start openWakeWord provider.") from exc

        self._stop_event.clear()
        self._running = True
        if self.auto_listen:
            self._thread = threading.Thread(
                target=self._listen_loop,
                name="atlas-openwakeword-listener",
                daemon=True,
            )
            self._thread.start()

        logger.info(
            "openwakeword_provider_started",
            extra={
                "wake_word": self.wake_word,
                "model_path": str(self.model_path),
                "inference_framework": self.inference_framework,
                "inference_threshold": self.inference_threshold,
            },
        )

    def stop(self) -> None:
        self._stop_event.set()
        self._running = False
        thread = self._thread
        self._thread = None
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.0)
        if self.microphone and self.microphone.is_running:
            self.microphone.stop()

    def listen(self, callback: WakeWordCallback) -> None:
        self._callback = callback

    def process_pending_frames(self, max_frames: int | None = None) -> int:
        processed = 0
        while self._running and (max_frames is None or processed < max_frames):
            if self.microphone is None:
                return processed
            frame = self.microphone.read_frame()
            if frame is None:
                return processed
            self.process_frame(frame)
            processed += 1
        return processed

    def process_frame(self, frame: AudioFrame) -> WakeWordEvent | None:
        if not self._running:
            logger.debug("openwakeword_frame_ignored_provider_not_running")
            return None

        if not _frame_is_openwakeword_compatible(frame):
            logger.warning(
                "openwakeword_frame_ignored_incompatible_format",
                extra={
                    "sample_rate": frame.sample_rate,
                    "channels": frame.channels,
                    "sample_width": frame.sample_width,
                },
            )
            return None

        if self._model is None:
            self._model = self._load_model()

        samples = _frame_to_openwakeword_samples(frame)
        try:
            prediction = self._model.predict(samples)
        except Exception as exc:
            raise WakeWordProviderError("openWakeWord inference failed.") from exc

        model_name, confidence = _highest_prediction_score(prediction)
        if confidence < self.inference_threshold:
            logger.debug(
                "openwakeword_prediction_below_threshold",
                extra={
                    "model": model_name,
                    "confidence": confidence,
                    "threshold": self.inference_threshold,
                },
            )
            return None

        event = WakeWordEvent(
            phrase=self.wake_word,
            confidence=confidence,
            timestamp=datetime.now(UTC),
            provider=self.provider_name,
            raw_payload={
                "model": model_name,
                "model_path": str(self.model_path),
                "score": confidence,
                "inference_framework": self.inference_framework,
            },
        )
        logger.info(
            "openwakeword_detected",
            extra={"phrase": event.phrase, "confidence": event.confidence, "model": model_name},
        )
        if self._callback:
            self._callback(event)
        return event

    def _load_model(self) -> Any:
        if self.model_path is None:
            raise WakeWordProviderError("ATLAS_WAKE_WORD_MODEL_PATH is required.")

        factory = self._model_factory
        if factory is None:
            try:
                from openwakeword.model import Model
            except ImportError as exc:
                raise WakeWordProviderError("openwakeword package is not installed.") from exc
            factory = Model

        return factory(
            wakeword_models=[str(self.model_path)],
            inference_framework=self.inference_framework,
        )

    def _listen_loop(self) -> None:
        while self._running and not self._stop_event.is_set():
            try:
                processed = self.process_pending_frames(max_frames=1)
            except Exception:
                logger.exception("openwakeword_listen_loop_failed")
                self._running = False
                return

            if processed == 0:
                time.sleep(self.idle_sleep_seconds)


class WindowsSpeechWakeWordProvider:
    provider_name = "windows_speech"

    def __init__(
        self,
        wake_word: str,
        *,
        inference_threshold: float = 0.5,
        startup_timeout_seconds: float = 8.0,
        powershell_executable: str = "powershell.exe",
    ) -> None:
        self.wake_word = wake_word
        self.inference_threshold = inference_threshold
        self.startup_timeout_seconds = startup_timeout_seconds
        self.powershell_executable = powershell_executable
        self._callback: WakeWordCallback | None = None
        self._running = False
        self._process: subprocess.Popen[str] | None = None
        self._thread: threading.Thread | None = None
        self._ready_event = threading.Event()
        self._stop_event = threading.Event()
        self._startup_error: str | None = None
        self._script_path: Path | None = None

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        if os.name != "nt":
            raise WakeWordProviderError("Windows speech wake word provider requires Windows.")

        if self._running:
            return

        self._ready_event.clear()
        self._stop_event.clear()
        self._startup_error = None
        self._script_path = _write_windows_speech_script()
        command = [
            self.powershell_executable,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(self._script_path),
            "-Phrase",
            self.wake_word,
            "-Threshold",
            str(self.inference_threshold),
        ]
        try:
            self._process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        except Exception as exc:
            self._cleanup_script()
            raise WakeWordProviderError("Could not start Windows speech provider.") from exc

        self._running = True
        self._thread = threading.Thread(
            target=self._read_process_output,
            name="atlas-windows-speech-listener",
            daemon=True,
        )
        self._thread.start()
        ready = self._ready_event.wait(timeout=self.startup_timeout_seconds)
        if not ready or self._startup_error:
            error = self._startup_error or "Windows speech provider did not become ready."
            self.stop()
            raise WakeWordProviderError(error)

        logger.info(
            "windows_speech_provider_started",
            extra={
                "wake_word": self.wake_word,
                "inference_threshold": self.inference_threshold,
            },
        )

    def stop(self) -> None:
        self._stop_event.set()
        self._running = False
        process = self._process
        self._process = None
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2.0)

        thread = self._thread
        self._thread = None
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.0)
        self._cleanup_script()

    def listen(self, callback: WakeWordCallback) -> None:
        self._callback = callback

    def _read_process_output(self) -> None:
        process = self._process
        if process is None or process.stdout is None:
            self._startup_error = "Windows speech provider process has no output stream."
            self._ready_event.set()
            self._running = False
            return

        try:
            for raw_line in process.stdout:
                if self._stop_event.is_set():
                    break
                self._handle_process_line(raw_line.rstrip("\r\n"))
        finally:
            if not self._stop_event.is_set() and process.poll() not in {None, 0}:
                self._startup_error = self._startup_error or (
                    f"Windows speech provider exited with code {process.returncode}."
                )
                self._ready_event.set()
            self._running = False

    def _handle_process_line(self, line: str) -> None:
        if not line:
            return
        parsed = _parse_windows_speech_line(line)
        if parsed["kind"] == "ready":
            logger.info("windows_speech_provider_ready", extra={"recognizer": parsed["text"]})
            self._ready_event.set()
            return
        if parsed["kind"] == "error":
            self._startup_error = parsed["text"] or "Windows speech provider failed."
            logger.error("windows_speech_provider_error", extra={"error": self._startup_error})
            self._ready_event.set()
            return
        if parsed["kind"] == "heard":
            logger.info(
                "windows_speech_provider_heard_phrase",
                extra={"confidence": parsed["confidence"], "text": parsed["text"]},
            )
            return
        if parsed["kind"] != "detected":
            logger.debug("windows_speech_provider_output", extra={"line": line})
            return

        confidence = parsed["confidence"]
        if confidence < self.inference_threshold:
            return
        event = WakeWordEvent(
            phrase=self.wake_word,
            confidence=confidence,
            timestamp=datetime.now(UTC),
            provider=self.provider_name,
            raw_payload={"recognized_text": parsed["text"]},
        )
        logger.info(
            "windows_speech_detected",
            extra={"phrase": event.phrase, "confidence": event.confidence},
        )
        if self._callback:
            self._callback(event)

    def _cleanup_script(self) -> None:
        script_path = self._script_path
        self._script_path = None
        if script_path and script_path.exists():
            try:
                script_path.unlink()
            except OSError:
                logger.debug("windows_speech_temp_script_cleanup_failed", exc_info=True)


class VoskWakeWordProvider:
    provider_name = "vosk"

    def __init__(
        self,
        wake_word: str,
        *,
        model_path: str | Path | None = None,
        inference_threshold: float = 0.5,
        microphone: MicrophoneInput | None = None,
        model_factory: Callable[[str], Any] | None = None,
        recognizer_factory: Callable[[Any, int, str], Any] | None = None,
        input_device: str | None = None,
        buffer_frames: int = 50,
        auto_listen: bool = True,
        idle_sleep_seconds: float = 0.01,
    ) -> None:
        self.wake_word = wake_word
        self.model_path = Path(model_path).expanduser() if model_path else None
        self.inference_threshold = inference_threshold
        self.microphone = microphone
        self._model_factory = model_factory
        self._recognizer_factory = recognizer_factory
        self.input_device = input_device
        self.buffer_frames = buffer_frames
        self.auto_listen = auto_listen
        self.idle_sleep_seconds = idle_sleep_seconds
        self._callback: WakeWordCallback | None = None
        self._running = False
        self._model: Any | None = None
        self._recognizer: Any | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._available = model_factory is not None or _is_vosk_installed()

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        if not self._available:
            raise WakeWordProviderError("vosk package is not installed.")

        if self.model_path is None and self._model_factory is None:
            raise WakeWordProviderError("ATLAS_WAKE_WORD_MODEL_PATH is required for Vosk.")

        if self.model_path is not None and not self.model_path.exists():
            raise WakeWordProviderError(f"Vosk model does not exist: {self.model_path}")

        if self._running:
            return

        try:
            self._recognizer = self._recognizer or self._load_recognizer()
            self.microphone = self.microphone or SoundDeviceMicrophoneInput(
                sample_rate=OPENWAKEWORD_SAMPLE_RATE,
                channels=OPENWAKEWORD_CHANNELS,
                sample_width=OPENWAKEWORD_SAMPLE_WIDTH,
                frame_duration_ms=OPENWAKEWORD_FRAME_DURATION_MS,
                device=self.input_device,
                buffer_frames=self.buffer_frames,
            )
            self.microphone.start()
        except Exception as exc:
            self._running = False
            if self.microphone and self.microphone.is_running:
                self.microphone.stop()
            raise WakeWordProviderError("Could not start Vosk wake word provider.") from exc

        self._stop_event.clear()
        self._running = True
        if self.auto_listen:
            self._thread = threading.Thread(
                target=self._listen_loop,
                name="atlas-vosk-wake-word-listener",
                daemon=True,
            )
            self._thread.start()

        logger.info(
            "vosk_wake_word_provider_started",
            extra={
                "wake_word": self.wake_word,
                "model_path": str(self.model_path) if self.model_path else None,
                "inference_threshold": self.inference_threshold,
            },
        )

    def stop(self) -> None:
        self._stop_event.set()
        self._running = False
        thread = self._thread
        self._thread = None
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.0)
        if self.microphone and self.microphone.is_running:
            self.microphone.stop()

    def listen(self, callback: WakeWordCallback) -> None:
        self._callback = callback

    def process_pending_frames(self, max_frames: int | None = None) -> int:
        processed = 0
        while self._running and (max_frames is None or processed < max_frames):
            if self.microphone is None:
                return processed
            frame = self.microphone.read_frame()
            if frame is None:
                return processed
            self.process_frame(frame)
            processed += 1
        return processed

    def process_frame(self, frame: AudioFrame) -> WakeWordEvent | None:
        if not self._running:
            logger.debug("vosk_frame_ignored_provider_not_running")
            return None

        if not _frame_is_openwakeword_compatible(frame):
            logger.warning(
                "vosk_frame_ignored_incompatible_format",
                extra={
                    "sample_rate": frame.sample_rate,
                    "channels": frame.channels,
                    "sample_width": frame.sample_width,
                },
            )
            return None

        recognizer = self._recognizer or self._load_recognizer()
        self._recognizer = recognizer
        try:
            accepted = bool(recognizer.AcceptWaveform(frame.data))
            raw_result = recognizer.Result() if accepted else recognizer.PartialResult()
        except Exception as exc:
            raise WakeWordProviderError("Vosk inference failed.") from exc

        text, confidence = _parse_vosk_result(raw_result)
        if not _contains_wake_phrase(text, self.wake_word):
            return None
        if confidence < self.inference_threshold:
            logger.debug(
                "vosk_prediction_below_threshold",
                extra={"confidence": confidence, "threshold": self.inference_threshold},
            )
            return None

        event = WakeWordEvent(
            phrase=self.wake_word,
            confidence=confidence,
            timestamp=datetime.now(UTC),
            provider=self.provider_name,
            raw_payload={"recognized_text": text, "model_path": str(self.model_path)},
        )
        logger.info(
            "vosk_wake_word_detected",
            extra={"phrase": event.phrase, "confidence": event.confidence, "text": text},
        )
        if self._callback:
            self._callback(event)
        reset = getattr(recognizer, "Reset", None)
        if callable(reset):
            reset()
        return event

    def _load_recognizer(self) -> Any:
        model = self._model
        if model is None:
            model = self._load_model()
            self._model = model

        grammar = json.dumps([self.wake_word, "[unk]"])
        factory = self._recognizer_factory
        if factory is None:
            try:
                from vosk import KaldiRecognizer
            except ImportError as exc:
                raise WakeWordProviderError("vosk package is not installed.") from exc
            factory = KaldiRecognizer

        recognizer = factory(model, OPENWAKEWORD_SAMPLE_RATE, grammar)
        set_words = getattr(recognizer, "SetWords", None)
        if callable(set_words):
            set_words(True)
        return recognizer

    def _load_model(self) -> Any:
        if self.model_path is None:
            raise WakeWordProviderError("ATLAS_WAKE_WORD_MODEL_PATH is required for Vosk.")

        factory = self._model_factory
        if factory is None:
            try:
                from vosk import Model, SetLogLevel
            except ImportError as exc:
                raise WakeWordProviderError("vosk package is not installed.") from exc
            SetLogLevel(-1)
            factory = Model
        return factory(str(self.model_path))

    def _listen_loop(self) -> None:
        while self._running and not self._stop_event.is_set():
            try:
                processed = self.process_pending_frames(max_frames=1)
            except Exception:
                logger.exception("vosk_wake_word_listen_loop_failed")
                self._running = False
                return

            if processed == 0:
                time.sleep(self.idle_sleep_seconds)


class WakeWordListener:
    def __init__(
        self,
        config: AtlasConfig,
        provider: WakeWordProvider | None = None,
        lifecycle: AtlasLifecycle | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self.provider = provider or create_wake_word_provider(
            config.wake_word_provider,
            config.wake_word,
            model_path=config.wake_word_model_path,
            inference_threshold=config.wake_word_confidence_threshold,
            inference_framework=config.wake_word_inference_framework,
            allow_mock_fallback=config.wake_word_allow_mock_fallback,
            input_device=config.audio_input_device,
            buffer_frames=config.audio_buffer_frames,
        )
        self.lifecycle = lifecycle
        self.clock = clock
        self._callbacks: list[WakeWordCallback] = []
        self._last_triggered_at: float | None = None
        self._started = False

    @property
    def is_running(self) -> bool:
        return self._started and self.provider.is_running

    def add_callback(self, callback: WakeWordCallback) -> None:
        self._callbacks.append(callback)

    def listen(self, callback: WakeWordCallback) -> None:
        self.add_callback(callback)

    def reset_cooldown(self) -> None:
        self._last_triggered_at = None

    def start(self) -> bool:
        if self.is_running:
            logger.debug("wake_word_listener_start_ignored_already_running")
            return True

        try:
            self.provider.listen(self._handle_event)
            self.provider.start()
        except Exception:
            logger.exception("wake_word_listener_start_failed")
            self._started = False
            return False

        self._started = self.provider.is_running
        if self.lifecycle and self._started:
            self.lifecycle.start_wake_word_listening()

        if self._started:
            logger.info(
                "wake_word_listener_started",
                extra={
                    "wake_word": self.config.wake_word,
                    "provider": getattr(
                        self.provider,
                        "provider_name",
                        self.config.wake_word_provider,
                    ),
                    "configured_provider": self.config.wake_word_provider,
                    "cooldown_seconds": self.config.wake_word_cooldown_seconds,
                    "confidence_threshold": self.config.wake_word_confidence_threshold,
                },
            )
        else:
            logger.warning(
                "wake_word_listener_provider_not_running",
                extra={"provider": self.config.wake_word_provider},
            )
        return self._started

    def stop(self) -> None:
        if not self._started and not self.provider.is_running:
            logger.debug("wake_word_listener_stop_ignored_not_running")
            return

        try:
            self.provider.stop()
        except Exception:
            logger.exception("wake_word_listener_stop_failed")
        finally:
            self._started = False
            logger.info("wake_word_listener_stopped")

    def _handle_event(self, event: WakeWordEvent) -> None:
        if not self._matches_configured_phrase(event.phrase):
            logger.debug(
                "wake_word_event_ignored_phrase_mismatch",
                extra={"phrase": event.phrase, "expected": self.config.wake_word},
            )
            return

        if event.confidence < self.config.wake_word_confidence_threshold:
            logger.info(
                "wake_word_event_ignored_low_confidence",
                extra={
                    "phrase": event.phrase,
                    "confidence": event.confidence,
                    "threshold": self.config.wake_word_confidence_threshold,
                },
            )
            return

        now = self.clock()
        if self._is_in_cooldown(now):
            logger.info(
                "wake_word_event_ignored_cooldown",
                extra={
                    "phrase": event.phrase,
                    "cooldown_seconds": self.config.wake_word_cooldown_seconds,
                },
            )
            return

        self._last_triggered_at = now
        logger.info(
            "wake_word_event_accepted",
            extra={
                "phrase": event.phrase,
                "confidence": event.confidence,
                "provider": event.provider,
            },
        )

        if self.lifecycle:
            self.lifecycle.wake_word_detected(event)

        for callback in list(self._callbacks):
            try:
                callback(event)
            except Exception:
                logger.exception("wake_word_listener_callback_failed")

    def _is_in_cooldown(self, now: float) -> bool:
        if self._last_triggered_at is None:
            return False
        elapsed = now - self._last_triggered_at
        return elapsed < self.config.wake_word_cooldown_seconds

    def _matches_configured_phrase(self, phrase: str) -> bool:
        return _normalize_phrase(phrase) == _normalize_phrase(self.config.wake_word)


def create_wake_word_provider(
    provider_name: str,
    wake_word: str,
    *,
    model_path: str | Path | None = None,
    inference_threshold: float = 0.5,
    inference_framework: str = "onnx",
    allow_mock_fallback: bool = True,
    microphone: MicrophoneInput | None = None,
    model_factory: OpenWakeWordModelFactory | None = None,
    input_device: str | None = None,
    buffer_frames: int = 50,
    auto_listen: bool = True,
) -> WakeWordProvider:
    normalized = provider_name.strip().casefold()
    if normalized in {"windows_speech", "windowsspeech", "windows"}:
        provider = WindowsSpeechWakeWordProvider(
            wake_word,
            inference_threshold=inference_threshold,
        )
        if not allow_mock_fallback:
            return provider

        return FallbackWakeWordProvider(
            primary=provider,
            fallback=MockWakeWordProvider(wake_word=wake_word),
        )

    if normalized == "vosk":
        if model_factory is None and not _is_vosk_installed():
            return _mock_or_unavailable_vosk(
                wake_word,
                allow_mock_fallback=allow_mock_fallback,
                reason="vosk package is not installed",
            )

        if not model_path:
            return _mock_or_unavailable_vosk(
                wake_word,
                allow_mock_fallback=allow_mock_fallback,
                reason="ATLAS_WAKE_WORD_MODEL_PATH is not set",
            )

        expanded_model_path = Path(model_path).expanduser()
        if not expanded_model_path.exists():
            return _mock_or_unavailable_vosk(
                wake_word,
                allow_mock_fallback=allow_mock_fallback,
                reason=f"Vosk model does not exist: {expanded_model_path}",
            )

        return VoskWakeWordProvider(
            wake_word,
            model_path=expanded_model_path,
            inference_threshold=inference_threshold,
            microphone=microphone,
            model_factory=model_factory,
            input_device=input_device,
            buffer_frames=buffer_frames,
            auto_listen=auto_listen,
        )

    if normalized in {"openwakeword", "open_wake_word"}:
        if model_factory is None and not _is_openwakeword_installed():
            return _mock_or_unavailable_openwakeword(
                wake_word,
                allow_mock_fallback=allow_mock_fallback,
                reason="openwakeword package is not installed",
            )

        if not model_path:
            return _mock_or_unavailable_openwakeword(
                wake_word,
                allow_mock_fallback=allow_mock_fallback,
                reason="ATLAS_WAKE_WORD_MODEL_PATH is not set",
            )

        expanded_model_path = Path(model_path).expanduser()
        if not expanded_model_path.exists():
            return _mock_or_unavailable_openwakeword(
                wake_word,
                allow_mock_fallback=allow_mock_fallback,
                reason=f"wake word model does not exist: {expanded_model_path}",
            )

        provider = OptionalOpenWakeWordProvider(
            wake_word,
            model_path=expanded_model_path,
            inference_threshold=inference_threshold,
            inference_framework=inference_framework,
            microphone=microphone,
            model_factory=model_factory,
            input_device=input_device,
            buffer_frames=buffer_frames,
            auto_listen=auto_listen,
        )
        if not allow_mock_fallback:
            return provider

        return FallbackWakeWordProvider(
            primary=provider,
            fallback=MockWakeWordProvider(wake_word=wake_word),
        )

    if normalized != "mock":
        logger.warning(
            "unknown_wake_word_provider_falling_back_to_mock", extra={"provider": normalized}
        )
    return MockWakeWordProvider(wake_word=wake_word)


def create_wake_word_provider_from_config(
    config: AtlasConfig,
    *,
    microphone: MicrophoneInput | None = None,
    model_factory: OpenWakeWordModelFactory | None = None,
    auto_listen: bool = True,
) -> WakeWordProvider:
    return create_wake_word_provider(
        config.wake_word_provider,
        config.wake_word,
        model_path=config.wake_word_model_path,
        inference_threshold=config.wake_word_confidence_threshold,
        inference_framework=config.wake_word_inference_framework,
        allow_mock_fallback=config.wake_word_allow_mock_fallback,
        microphone=microphone,
        model_factory=model_factory,
        input_device=config.audio_input_device,
        buffer_frames=config.audio_buffer_frames,
        auto_listen=auto_listen,
    )


def describe_wake_word_setup(config: AtlasConfig) -> WakeWordSetupStatus:
    provider = config.wake_word_provider.strip().casefold()
    model_path = (
        str(Path(config.wake_word_model_path).expanduser()) if config.wake_word_model_path else None
    )
    allow_fallback = config.wake_word_allow_mock_fallback

    if provider == "mock":
        return WakeWordSetupStatus(
            provider="mock",
            active_provider="mock",
            ready_for_real_mode=False,
            mock_fallback_allowed=True,
            mock_fallback_active=True,
            user_message="Mock wake word active",
            setup_hint="Use openwakeword, vosk or windows_speech for manual real wake tests.",
        )

    if provider in {"windows_speech", "windowsspeech", "windows"}:
        if os.name != "nt":
            return _wake_word_unavailable_status(
                provider="windows_speech",
                reason="Windows speech requires Windows.",
                setup_hint=(
                    "Use this provider on Windows with a local speech recognizer, "
                    "or choose openwakeword with ATLAS_WAKE_WORD_MODEL_PATH."
                ),
                allow_fallback=allow_fallback,
                model_path=model_path,
            )
        return WakeWordSetupStatus(
            provider="windows_speech",
            active_provider="windows_speech",
            ready_for_real_mode=True,
            mock_fallback_allowed=allow_fallback,
            mock_fallback_active=False,
            user_message="Windows speech wake word will use the default microphone",
            setup_hint=(
                "Install a Windows Speech recognizer for the current language if startup fails. "
                "Keep ATLAS_WAKE_WORD_ALLOW_MOCK_FALLBACK=true for safe fallback."
            ),
            model_path=model_path,
        )

    if provider == "vosk":
        if not _is_vosk_installed():
            return _wake_word_unavailable_status(
                provider="vosk",
                reason="vosk package is not installed.",
                setup_hint='Install with python -m pip install -e ".[dev,speech]".',
                allow_fallback=allow_fallback,
                model_path=model_path,
            )
        if not model_path:
            return _wake_word_unavailable_status(
                provider="vosk",
                reason="ATLAS_WAKE_WORD_MODEL_PATH is required for Vosk.",
                setup_hint="Set ATLAS_WAKE_WORD_MODEL_PATH to a local Vosk model folder.",
                allow_fallback=allow_fallback,
                model_path=model_path,
            )
        if not Path(model_path).exists():
            return _wake_word_unavailable_status(
                provider="vosk",
                reason=f"Vosk model does not exist: {model_path}",
                setup_hint="Point ATLAS_WAKE_WORD_MODEL_PATH to an existing local model folder.",
                allow_fallback=allow_fallback,
                model_path=model_path,
            )
        return WakeWordSetupStatus(
            provider="vosk",
            active_provider="vosk",
            ready_for_real_mode=True,
            mock_fallback_allowed=allow_fallback,
            mock_fallback_active=False,
            user_message="Vosk wake word model is configured",
            setup_hint="Vosk listens at 16 kHz mono 16-bit PCM.",
            model_path=model_path,
        )

    if provider in {"openwakeword", "open_wake_word"}:
        if not _is_openwakeword_installed():
            return _wake_word_unavailable_status(
                provider="openwakeword",
                reason="openwakeword package is not installed.",
                setup_hint='Install with python -m pip install -e ".[dev,wake-word]".',
                allow_fallback=allow_fallback,
                model_path=model_path,
            )
        if not model_path:
            return _wake_word_unavailable_status(
                provider="openwakeword",
                reason="ATLAS_WAKE_WORD_MODEL_PATH is required for openWakeWord.",
                setup_hint="Set ATLAS_WAKE_WORD_MODEL_PATH to a custom Hey Atlas .onnx model.",
                allow_fallback=allow_fallback,
                model_path=model_path,
            )
        if not Path(model_path).exists():
            return _wake_word_unavailable_status(
                provider="openwakeword",
                reason=f"wake word model does not exist: {model_path}",
                setup_hint="Point ATLAS_WAKE_WORD_MODEL_PATH to an existing .onnx model file.",
                allow_fallback=allow_fallback,
                model_path=model_path,
            )
        if config.wake_word_inference_framework.casefold() not in {"onnx", "tflite"}:
            return _wake_word_unavailable_status(
                provider="openwakeword",
                reason="openWakeWord inference framework must be onnx or tflite.",
                setup_hint="Set ATLAS_WAKE_WORD_INFERENCE_FRAMEWORK=onnx.",
                allow_fallback=allow_fallback,
                model_path=model_path,
            )
        return WakeWordSetupStatus(
            provider="openwakeword",
            active_provider="openwakeword",
            ready_for_real_mode=True,
            mock_fallback_allowed=allow_fallback,
            mock_fallback_active=False,
            user_message="openWakeWord model is configured",
            setup_hint="openWakeWord expects 16 kHz mono 16-bit PCM wake frames.",
            model_path=model_path,
        )

    return _wake_word_unavailable_status(
        provider=provider or "mock",
        reason=f"Unknown wake word provider: {provider}",
        setup_hint="Use mock, openwakeword, vosk or windows_speech.",
        allow_fallback=True,
        model_path=model_path,
    )


def _wake_word_unavailable_status(
    *,
    provider: str,
    reason: str,
    setup_hint: str,
    allow_fallback: bool,
    model_path: str | None,
) -> WakeWordSetupStatus:
    return WakeWordSetupStatus(
        provider=provider,
        active_provider="mock" if allow_fallback else provider,
        ready_for_real_mode=False,
        mock_fallback_allowed=allow_fallback,
        mock_fallback_active=allow_fallback,
        user_message=f"{provider} not ready; mock fallback active"
        if allow_fallback
        else f"{provider} not ready",
        setup_hint=f"{reason} {setup_hint}",
        model_path=model_path,
    )


def _normalize_phrase(phrase: str) -> str:
    return " ".join(phrase.strip().casefold().split())


def _mock_or_unavailable_openwakeword(
    wake_word: str,
    *,
    allow_mock_fallback: bool,
    reason: str,
) -> WakeWordProvider:
    if allow_mock_fallback:
        logger.warning("wake_word_provider_falling_back_to_mock", extra={"reason": reason})
        return MockWakeWordProvider(wake_word=wake_word)

    logger.warning("openwakeword_provider_unavailable", extra={"reason": reason})
    return OptionalOpenWakeWordProvider(wake_word)


def _is_openwakeword_installed() -> bool:
    return importlib.util.find_spec("openwakeword") is not None


def _is_vosk_installed() -> bool:
    return importlib.util.find_spec("vosk") is not None


def _mock_or_unavailable_vosk(
    wake_word: str,
    *,
    allow_mock_fallback: bool,
    reason: str,
) -> WakeWordProvider:
    if allow_mock_fallback:
        logger.warning("wake_word_provider_falling_back_to_mock", extra={"reason": reason})
        return MockWakeWordProvider(wake_word=wake_word)

    logger.warning("vosk_provider_unavailable", extra={"reason": reason})
    return VoskWakeWordProvider(wake_word)


def _frame_is_openwakeword_compatible(frame: AudioFrame) -> bool:
    return (
        frame.sample_rate == OPENWAKEWORD_SAMPLE_RATE
        and frame.channels == OPENWAKEWORD_CHANNELS
        and frame.sample_width == OPENWAKEWORD_SAMPLE_WIDTH
    )


def _frame_to_openwakeword_samples(frame: AudioFrame) -> Any:
    try:
        import numpy as np

        return np.frombuffer(frame.data, dtype=np.int16)
    except ImportError:
        samples = array("h")
        samples.frombytes(frame.data)
        return samples


def _highest_prediction_score(prediction: Any) -> tuple[str, float]:
    if not isinstance(prediction, dict):
        return "openwakeword", _coerce_score(prediction)

    best_model = "openwakeword"
    best_score = 0.0
    for model_name, raw_score in prediction.items():
        score = _coerce_score(raw_score)
        if score >= best_score:
            best_model = str(model_name)
            best_score = score
    return best_model, best_score


def _coerce_score(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        pass

    item = getattr(value, "item", None)
    if callable(item):
        try:
            return float(item())
        except (TypeError, ValueError):
            pass

    try:
        values = list(value)
    except TypeError:
        return 0.0

    if not values:
        return 0.0
    return _coerce_score(values[-1])


def _parse_vosk_result(raw_result: Any) -> tuple[str, float]:
    if isinstance(raw_result, bytes):
        raw_result = raw_result.decode("utf-8", errors="replace")
    if not isinstance(raw_result, str):
        return "", 0.0
    try:
        decoded = json.loads(raw_result)
    except json.JSONDecodeError:
        return "", 0.0
    if not isinstance(decoded, dict):
        return "", 0.0

    text = decoded.get("text") or decoded.get("partial") or ""
    confidence = 1.0 if text else 0.0
    words = decoded.get("result")
    if isinstance(words, list):
        scores = [
            _coerce_score(word.get("conf"))
            for word in words
            if isinstance(word, dict) and word.get("conf") is not None
        ]
        if scores:
            confidence = sum(scores) / len(scores)
    return str(text), confidence


def _contains_wake_phrase(text: str, wake_word: str) -> bool:
    normalized_text = _normalize_phrase(text)
    normalized_wake_word = _normalize_phrase(wake_word)
    return (
        normalized_text == normalized_wake_word
        or normalized_wake_word in normalized_text.split(" . ")
        or f" {normalized_wake_word} " in f" {normalized_text} "
    )


def _write_windows_speech_script() -> Path:
    script = tempfile.NamedTemporaryFile(
        "w",
        suffix=".ps1",
        prefix="atlas-windows-speech-",
        encoding="utf-8",
        delete=False,
    )
    with script:
        script.write(WINDOWS_SPEECH_WAKE_WORD_SCRIPT)
    return Path(script.name)


def _parse_windows_speech_line(line: str) -> dict[str, Any]:
    parts = line.split("\t", 2)
    kind = parts[0].strip().casefold()
    if kind == "ready":
        return {"kind": "ready", "confidence": 0.0, "text": parts[1] if len(parts) > 1 else ""}
    if kind == "error":
        return {"kind": "error", "confidence": 0.0, "text": parts[1] if len(parts) > 1 else ""}
    if kind in {"heard", "detected"}:
        confidence = _coerce_score(parts[1]) if len(parts) > 1 else 0.0
        text = parts[2] if len(parts) > 2 else ""
        return {"kind": kind, "confidence": confidence, "text": text}
    return {"kind": "output", "confidence": 0.0, "text": line}


WINDOWS_SPEECH_WAKE_WORD_SCRIPT = r"""
param(
    [Parameter(Mandatory=$true)]
    [string]$Phrase,
    [double]$Threshold = 0.5
)

$ErrorActionPreference = "Stop"
$recognizer = $null

try {
    Add-Type -AssemblyName System.Speech
    $recognizers = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()
    if ($recognizers.Count -eq 0) {
        throw "No Windows speech recognizer is installed."
    }

    $currentCulture = [System.Globalization.CultureInfo]::CurrentCulture.Name
    $recognizerInfo = $recognizers |
        Where-Object { $_.Culture.Name -eq $currentCulture } |
        Select-Object -First 1
    if ($null -eq $recognizerInfo) {
        $recognizerInfo = $recognizers[0]
    }

    $recognizer = New-Object System.Speech.Recognition.SpeechRecognitionEngine($recognizerInfo)
    $recognizer.SetInputToDefaultAudioDevice()

    $choices = New-Object System.Speech.Recognition.Choices
    [void]$choices.Add($Phrase)

    $builder = New-Object System.Speech.Recognition.GrammarBuilder
    $builder.Culture = $recognizerInfo.Culture
    $builder.Append($choices)

    $grammar = New-Object System.Speech.Recognition.Grammar($builder)
    $grammar.Name = "AtlasWakeWord"
    $recognizer.LoadGrammar($grammar)

    [Console]::Out.WriteLine(
        "READY`t{0}`t{1}" -f $recognizerInfo.Culture.Name, $recognizerInfo.Description
    )
    [Console]::Out.Flush()

    while ($true) {
        $result = $recognizer.Recognize([TimeSpan]::FromMilliseconds(500))
        if ($null -eq $result) {
            continue
        }

        [Console]::Out.WriteLine("HEARD`t{0:0.000}`t{1}" -f $result.Confidence, $result.Text)
        [Console]::Out.Flush()

        if ($result.Confidence -ge $Threshold) {
            [Console]::Out.WriteLine(
                "DETECTED`t{0:0.000}`t{1}" -f $result.Confidence, $result.Text
            )
            [Console]::Out.Flush()
        }
    }
}
catch {
    [Console]::Out.WriteLine("ERROR`t{0}" -f $_.Exception.Message)
    [Console]::Out.Flush()
    exit 1
}
finally {
    if ($null -ne $recognizer) {
        $recognizer.Dispose()
    }
}
""".strip()
