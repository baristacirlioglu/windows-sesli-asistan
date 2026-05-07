from __future__ import annotations

import json
import logging
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from atlas.safety.masking import mask_sensitive_data


class StructuredJSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp_utc": datetime.fromtimestamp(record.created, tz=UTC)
            .isoformat()
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        # Include extra fields passed via extra=...
        extra_keys = set(record.__dict__.keys()) - set(
            logging.LogRecord("", 0, "", 0, "", (), None, None).__dict__.keys()
        )
        if extra_keys:
            extra_data = {key: getattr(record, key) for key in extra_keys}
            payload["extra"] = mask_sensitive_data(extra_data)

        return json.dumps(payload, default=str, sort_keys=True)


def setup_logging(
    level: str = "INFO",
    log_path: str | None = None,
    *,
    telemetry: Any | None = None,
) -> None:
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if log_path:
        Path(log_path).parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_path, encoding="utf-8"))

    formatter = StructuredJSONFormatter()
    for handler in handlers:
        handler.setFormatter(formatter)

    logging.basicConfig(
        level=numeric_level,
        handlers=handlers,
        force=True,
    )

    _setup_global_crash_reporting(telemetry=telemetry)


def _setup_global_crash_reporting(*, telemetry: Any | None = None) -> None:
    def handle_unhandled_exception(
        exc_type: type[BaseException],
        exc_value: BaseException,
        exc_traceback: Any,
    ) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return

        logging.getLogger("atlas.crash").critical(
            "unhandled_exception",
            exc_info=(exc_type, exc_value, exc_traceback),
            extra={"crash": True},
        )
        _record_crash_metric(
            telemetry,
            "crash.unhandled_exception",
            exc_type=exc_type,
            exc_value=exc_value,
        )

    sys.excepthook = handle_unhandled_exception

    def handle_thread_exception(args: threading.ExceptHookArgs) -> None:
        if issubclass(args.exc_type, KeyboardInterrupt):
            return

        logging.getLogger("atlas.crash.thread").critical(
            "unhandled_thread_exception",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
            extra={"crash": True, "thread_name": args.thread.name if args.thread else "unknown"},
        )
        _record_crash_metric(
            telemetry,
            "crash.unhandled_thread_exception",
            exc_type=args.exc_type,
            exc_value=args.exc_value,
            thread_name=args.thread.name if args.thread else "unknown",
        )

    threading.excepthook = handle_thread_exception


def _record_crash_metric(
    telemetry: Any | None,
    event_type: str,
    *,
    exc_type: type[BaseException],
    exc_value: BaseException | None,
    thread_name: str | None = None,
) -> None:
    if telemetry is None:
        return
    record = getattr(telemetry, "record", None)
    if not callable(record):
        return
    try:
        record(
            event_type,
            {
                "crash": True,
                "exception_type": exc_type.__name__,
                "message": str(exc_value) if exc_value else "",
                "thread_name": thread_name,
            },
        )
    except Exception:
        logging.getLogger(__name__).exception("telemetry_crash_metric_failed")
