"""Structured JSON logging and safe event buffering for NexaCore.

All log events are emitted as single-line JSON records suitable for ingestion
by the Amazon CloudWatch Agent from either stdout or the rotating log file.
Sensitive keys (tokens, secrets, passwords, cookies, authorization headers)
are strictly redacted before serialization or UI display.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import threading
from collections import deque
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from flask import g, has_request_context, request

REDACTED = "[REDACTED]"

SENSITIVE_KEY_PATTERN = re.compile(
    r"(passw|secret|token|auth|api[_-]?key|cookie|credential|session[_-]?id|private[_-]?key)",
    re.IGNORECASE,
)

# Extra fields that may be attached via logger.info(..., extra={...})
STRUCTURED_FIELDS = (
    "event",
    "method",
    "path",
    "status_code",
    "response_time_ms",
    "request_id",
    "source_module",
    "client_ip",
    "error_type",
    "category",
    "simulated",
    "metadata",
)


def utc_now_iso() -> str:
    """Return current UTC timestamp formatted in ISO-8601 with trailing Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def sanitize_value(key: str, value: Any) -> Any:
    """Redact sensitive values recursively while preserving safe operational fields."""
    if SENSITIVE_KEY_PATTERN.search(key):
        return REDACTED
    if isinstance(value, dict):
        return {str(k): sanitize_value(str(k), v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_value(key, item) for item in value]
    if isinstance(value, str):
        # Prevent multiline log injection and truncate oversized strings
        cleaned = value.replace("\r", " ").replace("\n", " ").strip()
        if len(cleaned) > 500:
            cleaned = cleaned[:497] + "..."
        return cleaned
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:200]


def sanitize_record_dict(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a JSON-safe, redacted copy of a log event dictionary."""
    return {str(k): sanitize_value(str(k), v) for k, v in payload.items()}


class EventRingBuffer:
    """Thread-safe bounded in-memory store for recent structured log events."""

    def __init__(self, maxlen: int = 500) -> None:
        self._lock = threading.Lock()
        self._events: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self._seq: int = 0

    def configure(self, maxlen: int) -> None:
        with self._lock:
            if self._events.maxlen != maxlen:
                self._events = deque(self._events, maxlen=maxlen)

    def clear(self) -> None:
        with self._lock:
            self._events.clear()
            self._seq = 0

    def append(self, event_record: dict[str, Any]) -> None:
        # Strip any internal traceback field before exposing to UI API
        safe_record = {
            k: v
            for k, v in event_record.items()
            if k not in {"exc_text", "stack_info", "traceback"}
        }
        with self._lock:
            self._seq += 1
            safe_record["event_id"] = f"evt-{self._seq:06d}"
            self._events.appendleft(safe_record)

    def list_events(
        self,
        *,
        level: str | None = None,
        search: str | None = None,
        module: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 500))
        level_norm = level.strip().upper() if level and level.strip().upper() != "ALL" else None
        module_norm = module.strip().lower() if module and module.strip().lower() != "all" else None
        search_norm = search.strip().lower() if search else None

        with self._lock:
            snapshot = list(self._events)

        results: list[dict[str, Any]] = []
        for item in snapshot:
            if level_norm and item.get("level") != level_norm:
                continue
            if module_norm and str(item.get("module", "")).lower() != module_norm:
                continue
            if search_norm:
                haystack = " ".join(
                    str(item.get(field, ""))
                    for field in ("message", "event", "module", "path", "request_id", "level", "category")
                ).lower()
                if search_norm not in haystack:
                    continue
            results.append(dict(item))
            if len(results) >= limit:
                break
        return results

    def counts_by_level(self) -> dict[str, int]:
        counts = {"INFO": 0, "WARNING": 0, "ERROR": 0, "CRITICAL": 0}
        with self._lock:
            for item in self._events:
                lvl = str(item.get("level", "INFO")).upper()
                if lvl in counts:
                    counts[lvl] += 1
        return counts

    def distinct_modules(self) -> list[str]:
        with self._lock:
            modules = {str(item.get("module", "nexacore")) for item in self._events}
        return sorted(m for m in modules if m)

    def total_buffered(self) -> int:
        with self._lock:
            return len(self._events)


class JsonLogFormatter(logging.Formatter):
    """Formats Python LogRecord instances into CloudWatch-ready JSON lines."""

    def __init__(self, app_name: str, environment: str) -> None:
        super().__init__()
        self.app_name = app_name
        self.environment = environment

    def build_payload(self, record: logging.LogRecord) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%S.%f"
            )[:-3]
            + "Z",
            "level": record.levelname,
            "application": self.app_name,
            "environment": self.environment,
            "event": getattr(record, "event", "application_log"),
            "message": record.getMessage(),
            "module": getattr(record, "source_module", None) or record.name,
        }

        if has_request_context():
            payload.setdefault("method", request.method)
            payload.setdefault("path", request.path)
            req_id = getattr(g, "request_id", None)
            if req_id:
                payload.setdefault("request_id", req_id)

        for field in STRUCTURED_FIELDS:
            if field in {"source_module", "event"}:
                continue
            val = getattr(record, field, None)
            if val is not None:
                payload[field] = val

        # Attach only exception type name, never raw tracebacks or secrets
        if record.exc_info and record.exc_info[0] is not None and "error_type" not in payload:
            payload["error_type"] = record.exc_info[0].__name__

        return sanitize_record_dict(payload)

    def format(self, record: logging.LogRecord) -> str:
        payload = self.build_payload(record)
        return json.dumps(payload, ensure_ascii=True, separators=(",", ":"))


class BufferLogHandler(logging.Handler):
    """Streams sanitized structured JSON log events into the in-memory ring buffer."""

    def __init__(self, buffer: EventRingBuffer, formatter: JsonLogFormatter) -> None:
        super().__init__()
        self._buffer = buffer
        self._json_formatter = formatter

    def emit(self, record: logging.LogRecord) -> None:
        try:
            payload = self._json_formatter.build_payload(record)
            self._buffer.append(payload)
        except Exception:
            self.handleError(record)


def configure_logging(
    *,
    app_name: str,
    environment: str,
    log_level: str,
    log_file: str,
    log_to_file: bool,
    max_bytes: int,
    backup_count: int,
    event_buffer: EventRingBuffer,
) -> tuple[logging.Logger, dict[str, Any]]:
    """Configure structured JSON logging to stdout, optional rotating file, and UI buffer."""
    level = getattr(logging, log_level.upper(), logging.INFO)
    logger = logging.getLogger("nexacore")
    logger.setLevel(level)
    logger.propagate = False

    # Clear existing handlers to prevent duplicate log entries on factory reloads
    for existing in list(logger.handlers):
        logger.removeHandler(existing)
        try:
            existing.close()
        except Exception:
            pass

    formatter = JsonLogFormatter(app_name=app_name, environment=environment)

    # 1. Stdout handler (captured by systemd/journald or container logs)
    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setLevel(level)
    stdout_handler.setFormatter(formatter)
    logger.addHandler(stdout_handler)

    # 2. Rotating local file handler (ingested by Amazon CloudWatch Agent)
    file_logging_active = False
    active_log_file = None
    if log_to_file and log_file:
        try:
            log_path = Path(log_file)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                filename=str(log_path),
                maxBytes=max_bytes,
                backupCount=backup_count,
                encoding="utf-8",
            )
            file_handler.setLevel(level)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
            file_logging_active = True
            active_log_file = str(log_path.name) if os.sep in str(log_path) else str(log_path)
            # Keep relative path friendly (e.g. logs/nexacore.log) without exposing host user dirs
            try:
                active_log_file = str(Path("logs") / log_path.name)
            except Exception:
                active_log_file = log_path.name
        except OSError:
            file_logging_active = False

    # 3. In-memory sanitized ring buffer for the System Logs page
    buffer_handler = BufferLogHandler(buffer=event_buffer, formatter=formatter)
    buffer_handler.setLevel(level)
    logger.addHandler(buffer_handler)

    # Reduce noise from Werkzeug default access logs so JSON request logs are authoritative
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    meta = {
        "level": logging.getLevelName(level),
        "format": "structured_json",
        "stdout_enabled": True,
        "file_enabled": file_logging_active,
        "log_file_name": active_log_file or "disabled",
        "max_file_bytes": max_bytes,
        "backup_count": backup_count,
        "redaction_enabled": True,
    }
    return logger, meta
