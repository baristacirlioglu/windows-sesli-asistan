from __future__ import annotations

import json
import logging
import sys
import threading

from atlas.app.logging_config import setup_logging


def test_structured_json_logging_masks_sensitive_data_and_includes_extras(tmp_path) -> None:
    log_file = tmp_path / "test.log"
    setup_logging(level="DEBUG", log_path=str(log_file))

    logger = logging.getLogger("test_logger")
    logger.info("This is a test message", extra={"api_key": "sk-secret-123", "some_id": 42})

    # Read the log file
    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])

    assert record["message"] == "This is a test message"
    assert record["level"] == "INFO"
    assert record["logger"] == "test_logger"
    assert "timestamp_utc" in record
    assert "extra" in record
    assert record["extra"]["some_id"] == 42
    assert record["extra"]["api_key"] == "[REDACTED]"


def test_global_crash_reporting_handles_unhandled_exceptions(tmp_path) -> None:
    log_file = tmp_path / "crash_test.log"
    setup_logging(level="DEBUG", log_path=str(log_file))

    # Trigger sys.excepthook directly
    try:
        raise ValueError("simulated crash")
    except ValueError:
        exc_type, exc_value, exc_traceback = sys.exc_info()
        sys.excepthook(exc_type, exc_value, exc_traceback)  # type: ignore

    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    crash_log = next(line for line in lines if "unhandled_exception" in line)
    record = json.loads(crash_log)

    assert record["level"] == "CRITICAL"
    assert record["logger"] == "atlas.crash"
    assert record["message"] == "unhandled_exception"
    assert record["extra"]["crash"] is True
    assert "ValueError: simulated crash" in record["exception"]


def test_global_crash_reporting_handles_thread_exceptions(tmp_path) -> None:
    log_file = tmp_path / "thread_crash_test.log"
    setup_logging(level="DEBUG", log_path=str(log_file))

    # Trigger threading.excepthook directly
    try:
        raise RuntimeError("simulated thread crash")
    except RuntimeError:
        exc_type, exc_value, exc_traceback = sys.exc_info()
        args = threading.ExceptHookArgs(
            (exc_type, exc_value, exc_traceback, threading.current_thread())
        )
        threading.excepthook(args)

    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    crash_log = next(line for line in lines if "unhandled_thread_exception" in line)
    record = json.loads(crash_log)

    assert record["level"] == "CRITICAL"
    assert record["logger"] == "atlas.crash.thread"
    assert record["message"] == "unhandled_thread_exception"
    assert record["extra"]["crash"] is True
    assert "thread_name" in record["extra"]
    assert "RuntimeError: simulated thread crash" in record["exception"]
