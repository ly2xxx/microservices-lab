"""One JSON object per log line on stdout, shared by the pod inspector, the AWS assist UI and the AWS assist tools
server (docs/aws-assist-workspace.md). Stdlib only. Field names follow OpenTelemetry's where one exists, so a collector
maps them without renaming. Never pass a query string, header value, token, password, cookie or request body."""
from __future__ import annotations

import json
import logging
import re
import sys
import uuid
from datetime import datetime, timezone

REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")  # an incoming X-Request-Id is kept only when it matches
_EXTRA_FIELDS = ("request_id", "method", "path", "status", "duration_ms", "error", "traceback", "tool", "outcome")


class JsonFormatter(logging.Formatter):
    """`ts`, `level`, `service`, `logger`, `msg`, then whichever request and error fields the record carries."""

    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "service": self.service,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for name in _EXTRA_FIELDS:
            if hasattr(record, name):
                payload[name] = getattr(record, name)
        return json.dumps(payload, ensure_ascii=False)


def setup(service: str) -> None:
    """The root logger at INFO, to stdout only (no log files: the root filesystem is read-only)."""
    root = logging.getLogger()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service))
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)


def new_request_id() -> str:
    return uuid.uuid4().hex
